from __future__ import annotations

from dataclasses import dataclass

from app.services.mora_service import Mora


@dataclass
class RuleResult:
    rule_id: int
    rule_name: str
    passed: bool
    mora_index: int | None
    expected: str | None
    detected: str | None
    explanation_vi: str


def parse_hl_pattern(hl_pattern: str) -> list[str]:
    cleaned = hl_pattern.replace("(", "").replace(")", "").replace(" ", "")
    return [token for token in cleaned.split("-") if token in {"H", "L"}]


def detect_drop_position(hl_labels: list[str]) -> int:
    for i in range(1, len(hl_labels)):
        if hl_labels[i - 1] == "H" and hl_labels[i] == "L":
            return i
    return 0


def check_pitch_rules(
    detected_hl: list[str],
    expected_hl: list[str],
    accent_type: str,
    mora_list: list[Mora],
) -> list[RuleResult]:
    results: list[RuleResult] = []
    if not detected_hl:
        return results

    first = detected_hl[0]
    rule1_passed = first == "L" or accent_type == "atamadaka"
    results.append(
        RuleResult(
            rule_id=1,
            rule_name="Initial Lowering",
            passed=rule1_passed,
            mora_index=0,
            expected="L" if accent_type != "atamadaka" else "H/L",
            detected=first,
            explanation_vi="Mora đầu tiên phải bắt đầu thấp (L), trừ khi từ thuộc loại atamadaka",
        )
    )

    if len(detected_hl) > 1 and detected_hl[0] == "L":
        rule2_passed = detected_hl[1] == "H"
        results.append(
            RuleResult(
                rule_id=2,
                rule_name="Mora 2 Rise",
                passed=rule2_passed,
                mora_index=1,
                expected="H",
                detected=detected_hl[1],
                explanation_vi="Mora thứ 2 phải lên cao (H) sau mora đầu thấp",
            )
        )
    else:
        results.append(
            RuleResult(
                rule_id=2,
                rule_name="Mora 2 Rise",
                passed=True,
                mora_index=1 if len(detected_hl) > 1 else None,
                expected=None,
                detected=None,
                explanation_vi="Mora thứ 2 phải lên cao (H) sau mora đầu thấp",
            )
        )

    drop_points = [i for i in range(1, len(detected_hl)) if detected_hl[i - 1] == "H" and detected_hl[i] == "L"]
    rule3_passed = len(drop_points) <= 1
    results.append(
        RuleResult(
            rule_id=3,
            rule_name="One Drop Rule",
            passed=rule3_passed,
            mora_index=drop_points[1] if len(drop_points) > 1 else (drop_points[0] if drop_points else None),
            expected="<=1 drop",
            detected=str(len(drop_points)),
            explanation_vi="Giọng chỉ được hạ xuống 1 lần duy nhất trong một từ tiếng Nhật",
        )
    )

    rule4_passed = True
    rule4_idx = None
    if drop_points:
        first_drop = drop_points[0]
        for i in range(first_drop, len(detected_hl)):
            if detected_hl[i] != "L":
                rule4_passed = False
                rule4_idx = i
                break
    results.append(
        RuleResult(
            rule_id=4,
            rule_name="Keep Low After Drop",
            passed=rule4_passed,
            mora_index=rule4_idx,
            expected="L",
            detected=detected_hl[rule4_idx] if rule4_idx is not None else None,
            explanation_vi="Sau khi giọng hạ xuống, không được lên cao trở lại trong cùng một từ",
        )
    )

    expected_drop = detect_drop_position(expected_hl)
    detected_drop = detect_drop_position(detected_hl)
    off = abs(expected_drop - detected_drop)
    rule5_passed = off <= 1
    results.append(
        RuleResult(
            rule_id=5,
            rule_name="Drop Position Accuracy",
            passed=rule5_passed,
            mora_index=detected_drop if detected_drop > 0 else None,
            expected=str(expected_drop),
            detected=str(detected_drop),
            explanation_vi=f"Giọng hạ xuống ở mora thứ {detected_drop} nhưng chuẩn là mora thứ {expected_drop}",
        )
    )
    return results


def compute_pitch_score(rule_results: list[RuleResult], match_percent: float) -> float:
    score = float(max(0.0, min(100.0, match_percent)))
    for rule in rule_results:
        if rule.passed:
            continue
        if rule.rule_id == 1:
            score -= 15
        elif rule.rule_id == 2:
            score -= 10
        elif rule.rule_id == 3:
            score -= 20
        elif rule.rule_id == 4:
            score -= 15
        elif rule.rule_id == 5:
            expected = int(rule.expected or 0)
            detected = int(rule.detected or 0)
            off = abs(expected - detected)
            score -= 10 if off <= 1 else 20
    return float(max(0.0, min(100.0, score)))
