"""Проверка JSON схем n8n: импорт не должен сломаться из-за опечатки в связях или учётках."""

import json
from pathlib import Path

import pytest

WF_DIR = Path(__file__).resolve().parents[2] / "n8n" / "workflows"
FILES = sorted(WF_DIR.glob("*.json")) + sorted((WF_DIR.parent / "alternatives").glob("*.json"))
KNOWN_CREDS = {"FlowHub API", "Telegram-бот", "Нейросеть (OpenAI-совместимый API)", "Почта (SMTP)", "Google Таблицы", "amoCRM"}


def test_all_workflows_present():
    names = [f.name for f in FILES]
    for prefix in ("00-", "01-", "01a-", "01b-", "02-", "03-", "04-", "05-"):
        assert any(n.startswith(prefix) for n in names), prefix


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_workflow_is_consistent(path):
    wf = json.loads(path.read_text(encoding="utf-8"))
    nodes = {n["name"]: n for n in wf["nodes"]}
    assert len(nodes) == len(wf["nodes"]), "имена узлов должны быть уникальны"
    ids = [n["id"] for n in wf["nodes"]]
    assert len(set(ids)) == len(ids)
    for src, outs in wf["connections"].items():
        assert src in nodes, f"связь из несуществующего узла {src}"
        for kind, branches in outs.items():
            for branch in branches:
                for link in branch:
                    assert link["node"] in nodes, f"{src} → несуществующий {link['node']}"
                    assert link["type"] == kind
    for n in wf["nodes"]:
        for ref in (n.get("credentials") or {}).values():
            assert ref["name"] in KNOWN_CREDS, ref["name"]
        if n["type"] == "n8n-nodes-base.webhook":
            assert n["parameters"]["path"] and n.get("webhookId")
    # нет «висячих» рабочих узлов: каждый, кроме триггеров и заметок, к чему-то подключён
    targets = {link["node"] for outs in wf["connections"].values() for b in outs.values() for br in b for link in br}
    sources = set(wf["connections"])  # подузлы (модель для AI-цепочки) подключены «из себя»
    for n in wf["nodes"]:
        t = n["type"]
        if n["name"] in sources and "ai_languageModel" in wf["connections"][n["name"]]:
            continue
        if t.endswith("stickyNote") or "trigger" in t.lower() or t.endswith(".webhook"):
            continue
        assert n["name"] in targets, f"узел «{n['name']}» ни к чему не подключён"


def test_no_secrets_in_workflows():
    for f in FILES:
        text = f.read_text(encoding="utf-8")
        assert "api.telegram.org/bot" not in text
        assert "sk-" not in text
