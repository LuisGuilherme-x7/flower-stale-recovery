"""Identidade dos datasets e dimensões da CNN, sem importar PyTorch."""

DATASETS = {
    "CIFAR10": ("uoft-cs/cifar10", "img", 3, 32),
    "FashionMNIST": ("zalando-datasets/fashion_mnist", "image", 1, 28),
}


def model_details(dataset):
    source, _, channels, size = DATASETS[dataset]
    pooled = ((size - 4) // 2 - 4) // 2
    flattened = 16 * pooled ** 2
    parameters = 6 * (channels * 25 + 1) + 16 * (6 * 25 + 1) + (
        120 * (flattened + 1) + 84 * 121 + 10 * 85
    )
    return dict(fonte=source, entrada=[channels, size, size], classes=10,
                entrada_fc1=flattened, parametros=parameters, bytes_float32=4 * parameters)
