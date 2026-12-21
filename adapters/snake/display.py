"""Interpret only the bundled rules. A published human study is context, not a rating."""

FIXTURE = "a453cded73bab23adcb58b061438b3078329e7a9770b2ec63775cfeb53e1bb84"


def experience_rules(manifest):
    if manifest["source"]["source_hash"] != FIXTURE:
        return {}
    return {"streak_goal": "至少吃到两颗果子", "cause_labels": {"果园/撞墙": "撞墙"}}


def experience_notes(path, m, z, groups, studies):
    if m["source"]["source_hash"] != FIXTURE or m["scenario"]["id"] != "orchard":
        return {}
    return {
        "context": {
            "label": "O’Hagan，GEM 2026，表 I–III",
            "url": "https://eprints.gla.ac.uk/395865/2/395865.pdf#page=4",
            "note": (
                "另一项 7×7 贪吃蛇实验中，18 人每种条件玩 5 局。回合制的乐趣均值是 5.67 / 7，"
                "自动移动是 5.61 / 7。目标和计分规则不同，这些数值仅供参照，不参与本作排名或预测。"
            ),
        }
    }
