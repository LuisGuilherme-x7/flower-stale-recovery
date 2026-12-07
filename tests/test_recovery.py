import unittest
from types import SimpleNamespace
from unittest.mock import patch

import torch
from flwr.app import ArrayRecord, ConfigRecord, RecordDict

from pytorchexample.metrics import Observations, queue_utilization
from pytorchexample.recovery import RecoveryQueue, Update, aggregation_group, can_retry, eligible, recent_decision
from pytorchexample.server_app import Experiment, Job
from run import scenario


def model(*values):
    return ArrayRecord({"w": torch.tensor(values, dtype=torch.float32)})


def update(task="x", node=11, origin=1):
    return Update(task, node, origin, origin + 2, 100, model(0, 1), 1.0)


PARTITIONS = {11: 0, 22: 1, 33: 2}


class RecoveryTests(unittest.TestCase):
    def test_version_boundaries(self):
        self.assertTrue(eligible(3, 3, 1))
        self.assertTrue(eligible(3, 2, 1))
        self.assertFalse(eligible(3, 1, 1))
        self.assertFalse(eligible(3, 4, 1))

    def test_zero_queue_and_busy_helper(self):
        queue = RecoveryQueue(0)
        item = update()
        self.assertEqual(queue.offer(item, [1], [1], PARTITIONS), ("direto", 1))
        self.assertEqual(queue.offer(item, [1], [], PARTITIONS), ("fila_cheia", None))
        self.assertEqual(queue.offer(item, [0], [0], PARTITIONS), ("sem_ajudante", None))

    def test_fifo_and_full(self):
        queue = RecoveryQueue(2)
        first, second = update(), update("y")
        self.assertEqual(queue.offer(first, [1], [], PARTITIONS)[0], "entrada")
        self.assertEqual(queue.offer(second, [1], [], PARTITIONS)[0], "entrada")
        self.assertEqual(queue.offer(update("z"), [1], [], PARTITIONS)[0], "fila_cheia")
        self.assertIsNone(queue.take([1], [], PARTITIONS))
        self.assertEqual(queue.take([1], [1], PARTITIONS), (first, 1))
        self.assertEqual(queue.take([1], [1], PARTITIONS), (second, 1))

    def test_recent_accept_reject_and_attempt_limit(self):
        item = update()
        global_arrays = model(1, 0)
        latest = {22: ("ref", 3, model(1, 1)), 33: ("obsoleta", 1, model(1, 0))}
        item.candidate = model(1, .2)
        self.assertTrue(recent_decision(item, global_arrays, latest, 3, 1)[0])
        self.assertFalse(recent_decision(item, global_arrays, latest, 5, 1)[0])
        item.candidate = model(1, 2)
        self.assertFalse(recent_decision(item, global_arrays, latest, 3, 1)[0])
        item.attempts = 1
        self.assertTrue(can_retry(item, 2))
        item.attempts = 2
        self.assertFalse(can_retry(item, 2))

    def test_mixed_group_and_identity(self):
        recovered = update()
        recovered.candidate, recovered.helper = model(1, 0), 22
        same_executor = update("y", 22)
        other = update("z", 33)
        self.assertEqual(aggregation_group([recovered, same_executor, other], 2), (recovered, other))
        self.assertEqual((recovered.node, recovered.examples), (11, 100))

    def test_same_origin_cannot_repeat_with_different_executor(self):
        recovered = update("stale", 11)
        recovered.candidate, recovered.helper = model(1, 0), 22
        normal = update("fresh", 11)
        independent = update("other", 33)
        self.assertFalse(aggregation_group([recovered, normal], 2))
        self.assertEqual(aggregation_group([recovered, normal, independent], 2),
                         (recovered, independent))

    def test_fifo_blocking_is_observed_without_skipping_head(self):
        cfg = scenario(NUM_CLIENTS=3, NUM_HELPERS=2, SLOW_CLIENT_PERCENTAGE=0)
        exp = Experiment(None, cfg, PARTITIONS)
        exp.pending["busy"] = Job(22, 0, 0, None)
        exp.queue.waiting.extend([update("head", 11), update("next", 33)])
        exp.promote()
        self.assertEqual([entry.id for entry in exp.queue.waiting], ["head", "next"])
        self.assertEqual(exp.obs.queue[-1]["evento"], "bloqueio_inicio")
        exp.pending["busy2"] = Job(11, 0, 0, None)
        exp.promote()
        self.assertEqual(exp.obs.queue[-1]["evento"], "bloqueio_fim")

    def test_drain_does_not_promote_waiting_recoveries(self):
        cfg = scenario(NUM_CLIENTS=3, NUM_HELPERS=1)
        exp = Experiment(SimpleNamespace(pull_messages=lambda ids: []), cfg, PARTITIONS)
        exp.queue.waiting.append(update("waiting", 22))
        with patch.object(exp, "promote") as promote:
            exp.collect(after_stop=True)
        promote.assert_not_called()
        self.assertEqual(len(exp.queue.waiting), 1)

    def test_quorum_four_uses_distinct_origins_and_executors(self):
        recovered = update("recovered", 11)
        recovered.candidate, recovered.helper = model(1, 0), 33
        origins = [update(str(i), i) for i in (11, 22, 33, 44, 55)]
        group = aggregation_group([recovered, *origins], 4)
        self.assertEqual({r.node for r in group}, {11, 22, 44, 55})
        self.assertIn(recovered, group)

    def test_sparse_evaluation_keeps_a_row_for_every_version(self):
        from pytorchexample import task
        exp = Experiment(None, scenario(NUM_CLIENTS=3, NUM_HELPERS=1, NUM_ROUNDS=23,
                                        EVALUATION_INTERVAL=10), PARTITIONS)
        with patch.object(task, "global_test"), patch.object(task, "evaluate", return_value=(1., 20., [])) as ev:
            for version in range(24):
                exp.version = version
                exp.record_version()
        self.assertEqual(ev.call_count, 4)
        self.assertEqual([r["agregacao"] for r in exp.obs.global_rows], list(range(24)))
        self.assertEqual([r["agregacao"] for r in exp.obs.global_rows if r["acuracia"] is not None], [0, 10, 20, 23])

    def test_recovery_momentum_independent_from_normal(self):
        from pytorchexample.client_app import recovery_momentum
        self.assertEqual(recovery_momentum(scenario(MOMENTUM=0.9, RECOVERY_MOMENTUM=0.0)), 0.0)
        self.assertEqual(recovery_momentum(scenario(MOMENTUM=0.0, RECOVERY_MOMENTUM=0.0)), 0.0)

    def test_duplicate_replies_consumed_once(self):
        cfg = scenario(NUM_CLIENTS=3, NUM_HELPERS=1)
        reply = SimpleNamespace(
            metadata=SimpleNamespace(reply_to_message_id="x", src_node_id=11),
            content=RecordDict({"arrays": model(1, 1), "info": ConfigRecord({
                "partition": 0, "version": 0, "examples": 50, "steps": 1,
            })}),
            has_error=lambda: False, has_content=lambda: True,
        )
        grid = SimpleNamespace(pull_messages=lambda ids: [reply, reply])
        experiment = Experiment(grid, cfg, PARTITIONS)
        experiment.pending["x"] = Job(11, 0, 0, None)
        experiment.collect()
        experiment.collect()
        self.assertEqual(len(experiment.buffer), 1)
        self.assertEqual([row["evento"] for row in experiment.obs.events], ["chegada"])
        self.assertEqual(len(experiment.obs.clients), 1)

    def test_stale_reply_routes_to_an_idle_helper(self):
        cfg = scenario(NUM_CLIENTS=3, NUM_HELPERS=1, SLOW_CLIENT_PERCENTAGE=0, QUEUE_CAPACITY=0)
        reply = SimpleNamespace(
            metadata=SimpleNamespace(reply_to_message_id="late", src_node_id=22),
            content=RecordDict({"arrays": model(1, 1), "info": ConfigRecord({
                "partition": 1, "version": 0, "examples": 50, "steps": 1,
            })}),
            has_error=lambda: False, has_content=lambda: True,
        )
        grid = SimpleNamespace(pull_messages=lambda ids: [reply], push_messages=lambda msgs: ["recovery"])
        experiment = Experiment(grid, cfg, PARTITIONS)
        experiment.version = 2
        experiment.pending["late"] = Job(22, 0, 0, None)
        with patch("pytorchexample.server_app.Message"):
            experiment.collect()
        self.assertFalse(experiment.buffer)
        job = experiment.pending["recovery"]
        self.assertEqual((job.node, job.update.id, job.update.origin, job.update.received_version), (11, "late", 0, 2))
        self.assertEqual(job.update.attempts, 1)

    def test_buffered_recovery_is_consumed_with_original_weight(self):
        cfg = scenario(NUM_CLIENTS=3, NUM_HELPERS=1)
        experiment = Experiment(None, cfg, PARTITIONS)
        experiment.version = 4
        experiment.arrays = model(1, 0)
        recovered = update()
        recovered.candidate, recovered.helper, recovered.attempts = model(1, .1), 22, 1
        normal = Update("n", 33, 4, 4, 300, model(1, 1), 2.0)
        experiment.buffer.extend([recovered, normal])
        experiment.latest[33] = ("n", 4, normal.arrays)
        with patch.object(experiment.model, "load_state_dict"), patch.object(experiment, "evaluate"):
            self.assertTrue(experiment.aggregate())
            self.assertFalse(experiment.aggregate())
        self.assertEqual(experiment.version, 5)
        self.assertEqual(experiment.counts, {11: 1, 22: 0, 33: 1})
        values = experiment.arrays.to_torch_state_dict()["w"]
        torch.testing.assert_close(values, torch.tensor([1, .775]))


class MetricsTests(unittest.TestCase):
    def test_weighted_queue(self):
        events = [{"tempo_s": 2, "ocupacao": 1}, {"tempo_s": 6, "ocupacao": 2},
                  {"tempo_s": 8, "ocupacao": 0}]
        self.assertEqual(queue_utilization(events, 2, 10), (0, 40))
        self.assertEqual(queue_utilization([], 0, 10), (None, None))

    def test_rates_drop_and_mrt(self):
        obs = Observations("teste", 2)
        obs.events = [
            dict(evento="chegada", id="a", tempo_s=1, chegada_s=1, idade=3),
            dict(evento="chegada", id="b", tempo_s=2, chegada_s=2, idade=1),
            dict(evento="recuperacao_enviada", id="a", tempo_s=2, tentativa=1),
            dict(evento="recuperacao_enviada", id="a", tempo_s=3, tentativa=2),
            dict(evento="chegada", id="c", tempo_s=4, chegada_s=4, idade=0),
            dict(evento="agregada", id="a", tempo_s=5, recuperada=True, idade=4, tentativa=2),
            dict(evento="descarte", id="b", tempo_s=6),
            dict(evento="pendente", id="c", tempo_s=8),
        ]
        obs.clients = [dict(id="a", tempo_s=2, modo="train.recovery", tentativa=1, steps=20),
                       dict(id="a", tempo_s=4, modo="train.recovery", tentativa=2, steps=20),
                       dict(id="b", tempo_s=2, modo="train", tentativa=0, steps=12),
                       dict(id="c", tempo_s=4, modo="train", tentativa=0, steps=7)]
        result = obs.calculate(10, 1)
        self.assertEqual(result["vazao_chegada"], .3)
        self.assertEqual(result["vazao_descarte"], .1)
        self.assertEqual(result["vazao_recuperacao"], .1)
        self.assertEqual(result["vazao_agregacao"], .1)
        self.assertAlmostEqual(result["drop"], 100 / 3)
        self.assertEqual(result["mrt"], 4)
        self.assertEqual(result["passos_recuperacao"], 40)
        self.assertEqual(result["passos_desperdicados"], 12)
        self.assertEqual(result["passos_pendentes"], 7)
        self.assertEqual(result["passos_agregados"], 40)
        obs.events.append(dict(evento="falha_tecnica", id="c", tempo_s=9))
        result = obs.calculate(10, 1)
        self.assertEqual(result["passos_falhas"], 7)
        self.assertEqual(result["passos_pendentes"], 0)
        self.assertEqual(result["passos_normais"] + result["passos_recuperacao"],
                         result["passos_agregados"] + result["passos_desperdicados"]
                         + result["passos_falhas"] + result["passos_pendentes"])


if __name__ == "__main__":
    unittest.main()



