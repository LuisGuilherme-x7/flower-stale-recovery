"""Executa uma configuração efetiva de A04 ou A05 sem acessar outros projetos."""
import argparse
import json

from run import ROOT, execute_study


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("auditoria", choices=("A04", "A05", "A06B"))
    parser.add_argument("execucao")
    parser.add_argument("--listar", action="store_true", help="Exibe a configuração sem treinamento")
    args = parser.parse_args()
    path = ROOT / "Auditorias" / args.auditoria / "config.json"
    tests = json.loads(path.read_text(encoding="utf-8-sig"))["tests"]
    if args.execucao not in tests:
        parser.error("Execuções disponíveis: " + ", ".join(tests))
    if args.listar:
        print(json.dumps(tests[args.execucao], indent=2, ensure_ascii=True))
    else:
        execute_study(f"{args.auditoria}_Reproducao_{args.execucao}", [tests[args.execucao]])
