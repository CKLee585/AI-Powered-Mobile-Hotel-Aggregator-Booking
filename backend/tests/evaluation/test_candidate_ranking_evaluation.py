from scripts.evaluate_candidate_ranking import evaluate


def test_week4_controlled_cases_retrieve_the_expected_hotel_in_top_three() -> None:
    report = evaluate()
    metrics = report["metrics"]

    assert metrics["text"]["top_3_accuracy"] == 1.0
    assert metrics["visual_clues"]["top_3_accuracy"] == 1.0
    assert metrics["combined"]["top_3_accuracy"] == 1.0


def test_week4_report_does_not_claim_the_final_platform_comparison() -> None:
    report = evaluate()

    assert report["comparison_to_existing_platforms"] == (
        "not_evaluated_in_week_4"
    )
    assert "does not claim" in report["scope"]
