import unittest
from types import SimpleNamespace

import torch
from flwr.app import ArrayRecord, RecordDict

import EC01
import EC02
import EC03
from pytorchexample import fedqs
from pytorchexample.server_app import fedavg
from run import scenario


def array(*values):
    return ArrayRecord({"weights": torch.tensor(values, dtype=torch.float32)})


class FedQSTests(unittest.TestCase):
    def test_quadrants_and_equalities(self):
        self.assertEqual(fedqs.quadrant(.3, .2, .6, .4), "FWBC")
        self.assertEqual(fedqs.quadrant(.3, .2, .1, .4), "FSBC")
        self.assertEqual(fedqs.quadrant(.1, .2, .6, .4), "SWBC")
        self.assertEqual(fedqs.quadrant(.1, .2, .1, .4), "SSBC")
        self.assertEqual(fedqs.quadrant(.2, .2, .4, .4), "SWBC")
        self.assertEqual(fedqs.quadrant(0, 0, None, 0), "inicial")

    def test_equations_and_feedback(self):
        cfg = scenario()
        self.assertEqual(fedqs.indicators({1: 3, 2: 1}, {1: .5, 2: .3}, 1), (.75, .5, .4))
        lr, momentum, feedback = fedqs.adapt("FWBC", .1, .5, .25, .6, .4, cfg)
        self.assertAlmostEqual(lr, .099)
        self.assertAlmostEqual(momentum, .2)
        self.assertFalse(feedback)
        lr, momentum, feedback = fedqs.adapt("FSBC", .1, .5, .25, .1, .4, cfg)
        self.assertEqual((lr, momentum, feedback), (.1, 0, True))
        lr, momentum, feedback = fedqs.adapt("SSBC", .195, 0, .25, .1, .4, cfg, 31)
        self.assertEqual((lr, momentum, feedback), (.2, 0, True))
        lr, momentum, feedback = fedqs.adapt("SSBC", .1, .1, .2, .2, .2, cfg, 29)
        self.assertAlmostEqual(lr, .104)
        self.assertAlmostEqual(momentum, .1)
        self.assertFalse(feedback)
        self.assertAlmostEqual(fedqs.class_spread([(4, 8), (11, 20)]), 30)

    def test_zero_and_negative_similarity(self):
        cfg = scenario()
        self.assertIsNone(fedqs.cosine(torch.zeros(2), torch.ones(2)))
        self.assertEqual(fedqs.cosine(torch.tensor([-1.]), torch.tensor([1.])), -1)
        self.assertEqual(fedqs.adapt("SWBC", .1, 0, .25, .2, 0, cfg)[1], .1)
        self.assertEqual(fedqs.adapt("SWBC", .1, .2, .25, .8, .01, cfg)[1], .9)

    def test_context_state_and_model_versions(self):
        state = RecordDict()
        a, b = array(1, 0), array(2, 0)
        meta, similarity = fedqs.history(state, a, 0, .1)
        self.assertEqual(meta["version"], 0)
        self.assertIsNone(similarity)
        fedqs.remember_update(state, a.to_torch_state_dict(), b.to_torch_state_dict(), .08, .4)
        # A persistência deve sobreviver à serialização do estado Flower.
        from flwr.common.serde import recorddict_from_proto, recorddict_to_proto
        state = recorddict_from_proto(recorddict_to_proto(state))
        meta, similarity = fedqs.history(state, b, 3, .1)
        self.assertEqual((meta["previous"], meta["version"], meta["lr"], meta["momentum"]), (0, 3, .08, .4))
        self.assertEqual(similarity, 1)
        meta, similarity = fedqs.history(state, b, 3, .1)
        self.assertEqual((meta["previous"], similarity), (0, 1))

    def test_weighted_fedavg(self):
        normal = SimpleNamespace(arrays=array(2, 0), candidate=None, examples=1)
        recovered = SimpleNamespace(arrays=array(0, 0), candidate=array(8, 4), examples=3)
        actual = fedavg([normal, recovered]).to_torch_state_dict()["weights"]
        torch.testing.assert_close(actual, torch.tensor([6.5, 3.]))

    def test_study_configurations(self):
        a, b, c = (module.scenarios() for module in (EC01, EC02, EC03))
        self.assertEqual([len(a),len(b),len(c)], [8,4,4])
        self.assertEqual({s["value"] for s in a}, set(EC01.SLOW_CLIENT_PERCENTAGES))
        self.assertEqual({s["value"] for s in b}, {1,2,4,6})
        self.assertEqual({s["value"] for s in c}, {0,2,4,8})
        for seed in EC01.SEEDS:
            ec1=[s["cfg"] for s in a if s["cfg"]["SEED"]==seed and s["policy"]=="Recover"]
            self.assertEqual(len({tuple(s["HELPER_PARTITIONS"]) for s in ec1}),1)
            self.assertTrue(all(set(x["SLOW_PARTITIONS"]) <= set(y["SLOW_PARTITIONS"]) for x,y in zip(ec1,ec1[1:])))
            ec2=[s["cfg"] for s in b if s["cfg"]["SEED"]==seed]
            self.assertTrue(all(set(x["HELPER_PARTITIONS"]) <= set(y["HELPER_PARTITIONS"]) for x,y in zip(ec2,ec2[1:])))
        for cfg in [s["cfg"] for s in a+b+c]:
            self.assertEqual((cfg["AGGREGATION_SIZE"],cfg["EVALUATION_INTERVAL"],cfg["MOMENTUM"]), (4,10,0.9))
            self.assertEqual((cfg["NUM_CLIENTS"], cfg["NUM_ROUNDS"], cfg["MAX_BATCHES"]), (20, 50, 0))
            self.assertFalse(set(cfg["SLOW_PARTITIONS"]) & set(cfg["HELPER_PARTITIONS"]))
        self.assertEqual(len(scenario()["SLOW_PARTITIONS"]), 2)
        with self.assertRaises(ValueError):
            scenario(SLOW_CLIENT_PERCENTAGE=90, NUM_HELPERS=3)


if __name__ == "__main__":
    unittest.main()

