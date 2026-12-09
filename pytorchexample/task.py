"""CNN e transformações do Quickstart PyTorch para CIFAR-10."""
from functools import lru_cache
from functools import partial

import torch
import torch.nn as nn
import torch.nn.functional as F
from datasets import disable_caching, load_dataset
from flwr_datasets import FederatedDataset
from flwr_datasets.partitioner import DirichletPartitioner, IidPartitioner
from torch.utils.data import DataLoader
from torchvision.transforms import Compose, Normalize, ToTensor
from pytorchexample.dataset_config import DATASETS, model_details


class Net(nn.Module):
    def __init__(self, dataset="CIFAR10"):
        super().__init__()
        details = model_details(dataset)
        self.conv1 = nn.Conv2d(details["entrada"][0], 6, 5)
        self.pool = nn.MaxPool2d(2, 2)
        self.conv2 = nn.Conv2d(6, 16, 5)
        self.fc1 = nn.Linear(details["entrada_fc1"], 120)
        self.fc2 = nn.Linear(120, 84)
        self.fc3 = nn.Linear(84, 10)

    def forward(self, x):
        x = self.pool(F.relu(self.conv1(x)))
        x = self.pool(F.relu(self.conv2(x)))
        x = x.flatten(1)
        x = F.relu(self.fc1(x))
        x = F.relu(self.fc2(x))
        return self.fc3(x)


@lru_cache(maxsize=2)
def transforms_for(dataset):
    channels = DATASETS[dataset][2]
    return Compose([ToTensor(), Normalize((0.5,) * channels, (0.5,) * channels)])


def apply_transforms(batch, dataset="CIFAR10"):
    column = DATASETS[dataset][1]
    transform = transforms_for(dataset)
    batch["img"] = [transform(img) for img in batch[column]]
    if column != "img":
        del batch[column]
    return batch


@lru_cache(maxsize=2)
def federated_data(count, distribution, alpha, seed, dataset="CIFAR10"):
    # Cada processo gera seus próprios índices derivados. O cache do CIFAR-10 é reaproveitado.
    disable_caching()
    if distribution == "IID":
        partitioner = IidPartitioner(count)
    else:
        partitioner = DirichletPartitioner(count, "label", alpha, seed=seed)
    return FederatedDataset(dataset=DATASETS[dataset][0], seed=seed, partitioners={"train": partitioner})


@lru_cache(maxsize=128)
def local_data(partition, count, distribution, alpha, seed, dataset="CIFAR10"):
    federated = federated_data(count, distribution, alpha, seed, dataset)
    split = federated.load_partition(partition).train_test_split(test_size=0.2, seed=seed)
    return split.with_transform(partial(apply_transforms, dataset=dataset))


@lru_cache(maxsize=2)
def global_test(dataset="CIFAR10"):
    test = load_dataset(DATASETS[dataset][0], split="test")
    return DataLoader(test.with_transform(partial(apply_transforms, dataset=dataset)), batch_size=128)


def train(model, loader, epochs, lr, momentum, clip, *, max_steps=0, anchor=None, mu=0.0):
    """O buffer SGD começa a cada tarefa, como a soma local da Equação 3."""
    model.train()
    optimizer = torch.optim.SGD(model.parameters(), lr=lr, momentum=momentum)
    steps, samples, total_loss = 0, 0, 0.0
    for _ in range(epochs):
        for batch in loader:
            optimizer.zero_grad()
            labels = batch["label"]
            loss = F.cross_entropy(model(batch["img"]), labels)
            if anchor is not None:
                loss = loss + mu / 2 * sum((weight - anchor[name]).square().sum()
                                           for name, weight in model.named_parameters())
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), float("inf") if clip is None else clip,
                                         error_if_nonfinite=True)
            optimizer.step()
            steps += 1
            samples += len(labels)
            total_loss += loss.item() * len(labels)
            if max_steps and steps == max_steps:
                return steps, samples, total_loss / samples
    return steps, samples, total_loss / samples


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    total_loss = 0.0
    totals = torch.zeros(10, dtype=torch.long)
    correct = torch.zeros_like(totals)
    for batch in loader:
        labels = batch["label"]
        logits = model(batch["img"])
        total_loss += F.cross_entropy(logits, labels, reduction="sum").item()
        matches = logits.argmax(1) == labels
        totals += labels.bincount(minlength=10)
        correct += labels[matches].bincount(minlength=10)
    return total_loss / len(loader.dataset), 100 * correct.sum().item() / len(loader.dataset), list(
        zip(correct.tolist(), totals.tolist()))

