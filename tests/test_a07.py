"""Valida infraestrutura A07 sem executar o simulador."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import EC01
import EC02
import EC03
import Teste_FashionMNIST
from estudos_a07 import ROOT, code_digest, environment, filesystem_path, get_json, key_for, read, run_study, valid_entry


class A07Tests(unittest.TestCase):
    def setUp(self):
        self.core=code_digest()
        self.env=environment()
        with patch.multiple(EC01, DATASET="CIFAR10", NUM_ROUNDS=100, SLOW_CLIENT_PERCENTAGES=[0,20,40,60]):
            self.cases=[case for case in EC01.scenarios() if case["value"]==40 and case["cfg"]["SEED"]==202]
        registry=get_json(ROOT/"Auditorias/A06B_Ajuste_Final/execucoes.json", {})
        self.records=[dict(registry[test], origem=f"A06B {test}") for test in ("T03","T04") if test in registry]
        if len(self.records)!=2 or not all(valid_entry(record,case["cfg"])
                                             for record,case in zip(self.records,self.cases)):
            self.skipTest("A06B validada e revisão local do CIFAR-10 são necessárias ao teste com dados históricos.")

    def test_reuse_and_only_plot_with_real_records(self):
        with TemporaryDirectory(prefix="teste_a07_",dir=ROOT) as path:
            base=Path(path)
            flags=dict(vars(EC01),DATASET="CIFAR10",PLOT_ACCURACY_TIME=True,REUSE_VALID_RESULTS=True,ONLY_PLOT=False)
            flags.pop("PLOT_FINAL_ACCURACY")  # Exercita o exportador histórico da A07B.
            with patch("estudos_a07.RESULTS",base),patch("estudos_a07.matrix",return_value=self.cases),                  patch("estudos_a07.train_one",side_effect=AssertionError("não deve treinar")):
                refs={key_for(case["cfg"],self.core,self.env): record
                      for case,record in zip(self.cases,self.records)}
                with patch("estudos_a07.reference_entries", return_value=refs):
                    run_study("EC01",flags)
                folder=next((base/"CIFAR10/EC01").glob("Execucao_*"))
                plan=json.loads((folder/"config.json").read_text(encoding="utf8"))
                self.assertEqual(plan["estado"],"completa")
                self.assertTrue(all(row["reaproveitada"] for row in plan["resultados"].values()))
                self.assertTrue((folder/"Dados/Resumo_Consolidado.csv").is_file())
                self.assertTrue((folder/"Selecionados/ACCURACY_TIME_descarte.pdf").is_file())
                self.assertTrue((folder/"Selecionados/ACCURACY_TIME_recuperacao.pdf").is_file())
                run_study("EC01",dict(flags,ONLY_PLOT=True,RESULTS_TO_PLOT=folder,PLOT_RECOVERY_TIMELINE=False))
                replotted=next(folder.glob("Replot_*"))
                self.assertTrue((replotted/"Selecionados/ACCURACY_TIME_descarte.png").is_file())
                self.assertFalse((replotted/"Graficos/linha_do_tempo_ampliada.png").exists())
                self.assertFalse(valid_entry(self.records[0],dict(self.cases[0]["cfg"],MOMENTUM=0)))

    def test_resume_skips_completed_case(self):
        with TemporaryDirectory(prefix="teste_a07_",dir=ROOT) as path:
            base=Path(path)
            options=dict(vars(EC01),DATASET="CIFAR10",REUSE_VALID_RESULTS=False,ONLY_PLOT=False)
            with patch("estudos_a07.RESULTS",base),patch("estudos_a07.matrix",return_value=self.cases),                  patch("graficos_a07.export_study"),                  patch("estudos_a07.train_one",side_effect=[self.records[0],KeyboardInterrupt]):
                with self.assertRaises(KeyboardInterrupt):
                    run_study("EC01",options)
            with patch("estudos_a07.RESULTS",base),patch("estudos_a07.matrix",return_value=self.cases),                  patch("graficos_a07.export_study"),patch("estudos_a07.train_one",return_value=self.records[1]) as mocked:
                run_study("EC01",options)
                mocked.assert_called_once()
                self.assertEqual(mocked.call_args.args[1]["id"],self.cases[1]["id"])
                self.assertEqual(len(list((base/"CIFAR10/EC01").glob("Execucao_*"))),1)

    def test_comparison_uses_historical_round_50_and_common_budgets(self):
        from graficos_a07 import compare_a06b, comparison_rows

        audit=get_json(ROOT/"Auditorias/A06B_Ajuste_Final/config.json")["tests"]
        case=Teste_FashionMNIST.scenarios()[0]
        record=self.records[0]
        historical=comparison_rows(ROOT/record["path"], audit["T03"])
        # A saída de 50 versões é uma fixture derivada do histórico. Nenhum Fashion-MNIST é treinado.
        fashion=historical[0][:51]
        plan={"casos":[case], "resultados":{case["id"]:record}}
        with TemporaryDirectory(prefix="teste_fashion_",dir=ROOT) as path:
            folder=Path(path)
            (folder/"Dados").mkdir()
            (folder/"Graficos").mkdir()
            with patch("graficos_a07.comparison_rows", side_effect=[(fashion,fashion[-1]),historical]):
                report=compare_a06b(folder,plan)
            self.assertIn("Final (50 / 100 agregações)",report)
            self.assertIn("| Descarte | 50 agregações | 38.71% | 38.71% |",report)
            self.assertEqual(len(list((folder/"Graficos").glob("A06B_Discard_*.png"))),3)
            csv=(folder/"Dados/Comparacao_A06B.csv").read_text(encoding="utf8")
            for budget in ("agregacao", "contribuicoes", "tempo_s", "passos"):
                self.assertIn(f",{budget},",csv)


class DatasetSelectionTests(unittest.TestCase):
    def test_ec01_paired_trends_keep_only_real_evaluations_and_undefined_waste(self):
        from graficos_ec01 import paired_curves

        def run(accuracy, waste):
            return (None, [
                {"agregacao":0,"acuracia":"10","passos_desperdicados":"0"},
                {"agregacao":1,"acuracia":"","passos_desperdicados":str(waste)},
                {"agregacao":2,"acuracia":str(accuracy),"passos_desperdicados":str(waste)},
            ])

        results = {
            (5,202): {"Discard":run(30,10),"Recover":run(32,8)},
            (5,303): {"Discard":run(40,10),"Recover":run(38,12)},
        }
        gains, reductions, records = paired_curves(results)
        self.assertEqual(gains["5%"][0].tolist(), [0,2])
        self.assertEqual(gains["5%"][1].tolist(), [0,0])
        self.assertAlmostEqual(gains["5%"][2][-1], 2**1.5)
        self.assertEqual(reductions["5%"][1][1:].tolist(), [0,0])
        self.assertEqual(sum(row["reducao_desperdicio_pct"]=="N/A" for row in records),2)

    def test_revision_reports_seed_variability_and_undefined_values(self):
        import numpy as np
        from graficos_a07b import points

        axis, values, deviation, _ = points({"efetividade": {0: [None], 2: [10, 20, 30], 4: [40]}})["efetividade"]
        np.testing.assert_array_equal(axis, [0, 2, 4])
        np.testing.assert_allclose(values, [np.nan, 20, 40], equal_nan=True)
        np.testing.assert_allclose(deviation, [np.nan, 10, np.nan], equal_nan=True)
        self.assertIsNone(points({"efetividade": {2: [20]}})["efetividade"][2])

    @unittest.skipUnless(os.name == "nt", "Limite de caminhos do Windows.")
    def test_reads_csv_at_a_legacy_windows_path(self):
        with TemporaryDirectory(dir=ROOT) as path:
            parent = Path(path) / ("a" * (221 - len(path)))
            parent.mkdir()
            recorded = parent / ("b" * 42 + ".csv")
            self.assertGreater(len(str(recorded)), 260)
            actual = filesystem_path(recorded)
            actual.write_text("agregacao,acuracia\n50,75.39\n", encoding="utf8")
            try:
                self.assertEqual(read(recorded), [{"agregacao": "50", "acuracia": "75.39"}])
            finally:
                actual.unlink()

    def test_studies_switch_dataset_without_changing_matrix(self):
        for study, count in ((EC01,8),(EC02,4),(EC03,4)):
            baseline=study.scenarios()
            with patch.object(study,"DATASET","CIFAR10"):
                cifar=study.scenarios()
            self.assertEqual(len(baseline),count)
            self.assertTrue(all(c["cfg"]["DATASET"]=="FashionMNIST" for c in baseline))
            self.assertEqual([dict(c["cfg"],DATASET="CIFAR10") for c in baseline],
                             [c["cfg"] for c in cifar])
        fashion=Teste_FashionMNIST.scenarios()
        self.assertEqual([(c["policy"],c["cfg"]["NUM_ROUNDS"]) for c in fashion],
                         [("Discard",50),("Recover",50)])
        self.assertNotEqual(
            key_for(fashion[0]["cfg"],"code",environment("FashionMNIST")),
            key_for(dict(fashion[0]["cfg"], DATASET="CIFAR10"),"code",environment()),
        )

    def test_reference_signatures_and_nested_partitions(self):
        from estudos_a07 import settings

        with patch.object(EC01,"SLOW_CLIENT_PERCENTAGES",[0,20,40,60]):
            slow_cases=EC01.scenarios()
        with patch.object(EC02,"SLOW_CLIENT_PERCENTAGE",40):
            helpers=EC02.scenarios()
        queue=EC03.scenarios()
        discard,recover=Teste_FashionMNIST.scenarios()
        anchor=[case for case in slow_cases if case["value"]==40]
        self.assertEqual(settings(anchor[0]["cfg"]), settings(discard["cfg"]))
        for case in (anchor[1], helpers[1], queue[1]):
            self.assertEqual(settings(case["cfg"]), settings(recover["cfg"]))
        slower=[case["cfg"] for case in slow_cases if case["policy"]=="Recover"]
        for a,b in zip(slower,slower[1:]):
            self.assertEqual(a["HELPER_PARTITIONS"], b["HELPER_PARTITIONS"])
            self.assertLess(set(a["SLOW_PARTITIONS"]), set(b["SLOW_PARTITIONS"]))
            self.assertFalse(set(b["HELPER_PARTITIONS"]) & set(b["SLOW_PARTITIONS"]))
        for a,b in zip(helpers,helpers[1:]):
            self.assertEqual(a["cfg"]["SLOW_PARTITIONS"], b["cfg"]["SLOW_PARTITIONS"])
            self.assertLess(set(a["cfg"]["HELPER_PARTITIONS"]), set(b["cfg"]["HELPER_PARTITIONS"]))


if __name__=="__main__":
    unittest.main()
