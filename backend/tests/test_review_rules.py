from app import review


def test_hard_review_catches_all_rule_families():
    design = {
        "function_type": "BUSINESS",
        "delivery_type": "CUSTOM",
        "project_designs": [
            {"project_name": "svc", "expected_files": ["a.py"]},
            {"project_name": "web", "expected_files": ["w.js"]},
        ],
    }
    code_dev = {
        "projects": [
            {
                "project_name": "svc",
                "application_type": "BUSINESS",
                "branch": "svc_feature1",
                "base_commit": "base",
                "head_commit": "head",
                "changed_files": [{"status": "M", "path": "a.py"}, {"status": "A", "path": "extra.py"}],
                "tests": {"status": "FAILED", "command": "pytest", "exit_code": 1},
                "diff": "+elderly = True\n+sk-1234567890abcdef\n",
            },
            {
                "project_name": "platform-x",
                "application_type": "PLATFORM",
                "branch": "platform-x_feature1",
                "base_commit": "base",
                "head_commit": "head",
                "changed_files": [{"status": "M", "path": "p.py"}],
                "tests": {"status": "PASSED", "command": "pytest", "exit_code": 0},
                "diff": "+print('hi')\n",
            },
        ]
    }
    hard = review.build_hard_review(
        design,
        code_dev,
        branch_records=[
            {"project_name": "other", "branch": "other_feature1", "project_type": "BUSINESS"}
        ],
        tree_projects={
            "svc": "BUSINESS",
            "web": "BUSINESS",
            "platform-x": "PLATFORM",
            "other": "BUSINESS",
        },
    )
    data, markdown = review.finalize_review(hard, feature_title="测试需求")
    rules = {finding["rule"] for finding in data["findings"]}
    assert {"R1", "R2", "R3", "R4", "R5", "R6"}.issubset(rules)
    assert data["overall"] == "FAIL"
    assert data["blocking_count"] >= 6
    assert "测试需求" in markdown
    assert "R1" in markdown
    # CHECK: model advice is advisory and cannot become an error.
    data2, _ = review.finalize_review(
        review.build_hard_review(
            {"function_type": "BUSINESS", "delivery_type": "PLATFORM", "project_designs": []},
            {"projects": []},
            branch_records=[],
            tree_projects={},
        ),
        model_findings=[
            {
                "project_name": "svc",
                "rule": "R1",
                "severity": "error",
                "message": "模型建议",
            }
        ],
    )
    model_findings = [f for f in data2["findings"] if f["source"] == "MODEL"]
    assert model_findings and model_findings[0]["severity"] == "warning"
    assert model_findings[0]["rule"] == "MODEL_REVIEW"
    assert data2["overall"] in {"PASS", "WARN"}


def test_r4_ignores_docstrings_but_flags_code():
    design = {
        "function_type": "BUSINESS",
        "delivery_type": "CUSTOM",
        "project_designs": [{"project_name": "svc", "expected_files": ["a.py"]}],
    }

    def review_for(diff: str):
        code_dev = {
            "projects": [
                {
                    "project_name": "svc",
                    "application_type": "BUSINESS",
                    "changed_files": [{"status": "M", "path": "a.py"}],
                    "tests": {"status": "PASSED", "command": "pytest", "exit_code": 0},
                    "diff": diff,
                }
            ]
        }
        hard = review.build_hard_review(
            design,
            code_dev,
            branch_records=[],
            tree_projects={"svc": "BUSINESS"},
        )
        return {finding["rule"] for finding in hard["findings"]}

    docstring_diff = (
        '+"""Hospital specific logic (for example a demo hospital\'s elderly priority rule) '
        'must live in custom applications."""\n'
    )
    assert "R4" not in review_for(docstring_diff)

    code_diff = '+if patient.get("age") >= 65:\n+    return True, "老年患者优先"\n'
    assert "R4" in review_for(code_diff)
