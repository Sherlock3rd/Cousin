"""Offline fixture only: no credentials, network, or production write path."""
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
from vendor.gddata_compare_view import render

ROOT = Path(__file__).resolve().parents[1]


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(stable(value).encode("utf-8")).hexdigest()


def validate(case, current):
    if current != case["baseline"]:
        raise ValueError("stale baseline")
    seen = set()
    for change in case["changes"]:
        table, row, field = change["table"], change["row_id"], change["field"]
        key = f"{table}/{row}/{field}"
        if key not in case["scope"] or (table, row) in seen:
            raise ValueError("scope or duplicate operation")
        seen.add((table, row))
        old = current[table].get(row)
        kind = change["kind"]
        if kind == "create":
            if old is not None or change.get("expected_absent") is not True:
                raise ValueError("create requires absent row")
            new = change["new"]
        elif kind == "update":
            if old is None or field not in old or stable(old[field]) != stable(change["expected_old"]):
                raise ValueError("expected_old mismatch")
            new = {**old, field: change["new"]}
        elif kind == "delete":
            if old is None or stable(old) != stable(change["expected_old"]):
                raise ValueError("delete baseline mismatch")
            continue
        else:
            raise ValueError("unknown operation")
        if set(new) != set(case["schema"][table]):
            raise ValueError("schema field mismatch")
        if any(type(v) is not int for v in new.values()):
            raise ValueError("int required; bool and string rejected")
        if new["Target"] <= 0 or str(new["RewardId"]) not in current["DemoReward"]:
            raise ValueError("range or reference invalid")


def manifest(case):
    # Display and confirmation include full context and baseline, not only a diff.
    identity = {k: case[k] for k in ("context", "schema", "baseline", "scope", "changes")}
    return {"review_id": digest(identity)[:16], "sha256": digest(identity), "identity": identity}


def simulate(case, current, approved_hash):
    validate(case, current)
    if approved_hash != manifest(case)["sha256"]:
        raise ValueError("current review approval required")
    after = copy.deepcopy(current)
    records = []
    for c in case["changes"]:
        rows, rid = after[c["table"]], c["row_id"]
        before = copy.deepcopy(rows.get(rid))
        if c["kind"] == "create":
            rows[rid] = copy.deepcopy(c["new"])
        elif c["kind"] == "update":
            rows[rid][c["field"]] = c["new"]
        else:
            del rows[rid]
        records.append({"operation": c, "before": before, "after": copy.deepcopy(rows.get(rid)), "status": "simulated"})
    return after, records


def expect_rejected(label, action, expected):
    try:
        action()
    except ValueError as error:
        if expected not in str(error):
            raise AssertionError(f"{label}: wrong rejection: {error}") from error
        return {"check": label, "status": "PASS", "reason": str(error)}
    raise AssertionError(f"{label}: invalid case accepted")


def main():
    case = json.loads((ROOT / "examples/case.json").read_text(encoding="utf-8"))
    baseline = case["baseline"]
    validate(case, baseline)
    review = manifest(case)
    checks = [{"check": "valid fixture", "status": "PASS"}]
    stale = copy.deepcopy(baseline)
    stale["DemoQuest"]["101"]["Target"] = 4
    checks.append(expect_rejected("stale baseline", lambda: validate(case, stale), "stale"))
    for label, value, expected in [("wrong type", "20", "int required"), ("bool as int", True, "int required"), ("missing reference", 999, "reference")]:
        bad = copy.deepcopy(case)
        bad["changes"][0]["new"] = value
        checks.append(expect_rejected(label, lambda: validate(bad, baseline), expected))
    bad = copy.deepcopy(case)
    bad["scope"] = []
    checks.append(expect_rejected("out of scope", lambda: validate(bad, baseline), "scope"))
    bad = copy.deepcopy(case)
    bad["changes"][0]["expected_old"] = 30
    checks.append(expect_rejected("wrong old value", lambda: validate(bad, baseline), "expected_old"))
    bad = copy.deepcopy(case)
    bad["changes"][2]["row_id"] = "199"
    bad["scope"].append("DemoQuest/199/<row>")
    checks.append(expect_rejected("duplicate create", lambda: validate(bad, baseline), "absent"))
    checks.append(expect_rejected("missing approval", lambda: simulate(case, baseline, None), "approval"))
    bad = copy.deepcopy(case)
    bad["context"]["project"] = "another-demo"
    checks.append(expect_rejected("cross-project approval", lambda: simulate(bad, baseline, review["sha256"]), "approval"))
    after, records = simulate(case, baseline, review["sha256"])
    assert after["DemoQuest"]["101"] == {"Target": 3, "RewardId": 20}
    assert after["DemoQuest"]["103"] == {"Target": 5, "RewardId": 10}
    assert "102" not in after["DemoQuest"]
    assert after["DemoQuest"]["199"] == baseline["DemoQuest"]["199"]
    assert after["DemoReward"] == baseline["DemoReward"]
    checks.append({"check": "simulated readback and unchanged rows", "status": "PASS"})
    output = ROOT / "examples/output"
    output.mkdir(exist_ok=True)
    def save(name, value):
        (output / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    save("validation.json", {"mode": "offline_simulation", "checks": checks})
    save("review.json", review)
    save("simulated-approval.json", {"simulated": True, "review_sha256": review["sha256"], "notice": "Not a real user approval"})
    save("simulated-apply.json", {"mode": "offline_simulation", "records": records})
    save("readback.json", {"mode": "offline_simulation", "rows": after})
    display = []
    for c in case["changes"]:
        display.append({"table": c["table"], "row_id": int(c["row_id"]), "field": c["field"], "field_id": "", "old": c.get("expected_old", "<missing>"), "new": c.get("new", "<deleted>"), "kind": c["kind"]})
    payload = {**review, "tables": ["DemoQuest"], "changes": display, "counts": dict(Counter(c["kind"] for c in display)), "row_count": 3}
    page = render(payload, "虚构离线示例 · 未连接服务 · 不代表用户批准", Path("examples/case.json"), Path("examples/output/validation.json"))
    page = page.replace("GDData 提交前", "离线示例")
    (output / "review.html").write_text(page, encoding="utf-8")
    lines = ["# 模拟变更日志", "", "仅从 simulated-apply.json 生成，不是线上提交记录。", "", f"Review: {review['sha256']}", ""]
    for record in records:
        c = record["operation"]
        lines.extend([f"## {c['kind']} {c['table']}/{c['row_id']}", "", "```json", json.dumps({"before": record["before"], "after": record["after"]}, ensure_ascii=False, indent=2), "```", ""])
    (output / "changelog.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"status": "PASS", "checks": len(checks), "review_id": review["review_id"], "output": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
