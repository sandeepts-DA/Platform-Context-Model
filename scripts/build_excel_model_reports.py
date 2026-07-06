#!/usr/bin/env python3
"""Build Excel reports for the routing models."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "excel_reports"

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9EAF7")
GOOD_FILL = PatternFill("solid", fgColor="C6EFCE")
BAD_FILL = PatternFill("solid", fgColor="FFC7CE")
NEUTRAL_FILL = PatternFill("solid", fgColor="FFF2CC")
TEXT_LIGHT = "FFFFFF"
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str).fillna("")


def _writable_output_path(path: Path) -> Path:
    if not path.exists():
        return path

    candidate = path
    suffix_idx = 1
    while True:
        try:
            with open(candidate, "rb+"):
                return candidate
        except PermissionError:
            candidate = path.with_name(f"{path.stem}_updated_{suffix_idx}{path.suffix}")
            suffix_idx += 1
            if not candidate.exists():
                return candidate


def _metrics_df(title: str, metrics: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "section": [title] * 3,
            "metric": ["accuracy", "macro_f1", "weighted_f1"],
            "value": [
                float(metrics.get("accuracy", 0.0)),
                float(metrics.get("macro_f1", 0.0)),
                float(metrics.get("weighted_f1", 0.0)),
            ],
        }
    )


def _dict_items_df(title: str, payload: dict) -> pd.DataFrame:
    rows = [{"section": title, "key": str(key), "value": value} for key, value in payload.items()]
    return pd.DataFrame(rows)


def _write_table(writer: pd.ExcelWriter, sheet_name: str, df: pd.DataFrame, startrow: int = 0) -> int:
    df.to_excel(writer, sheet_name=sheet_name, startrow=startrow, index=False)
    return startrow + len(df) + 2


def _autosize_sheet(writer: pd.ExcelWriter, sheet_name: str, freeze: str = "A2") -> None:
    ws = writer.book[sheet_name]
    ws.freeze_panes = freeze
    for row in ws.iter_rows(min_row=1, max_row=1):
        for cell in row:
            cell.font = Font(bold=True, color=TEXT_LIGHT)
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = THIN_BORDER
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = THIN_BORDER
    for column_cells in ws.columns:
        max_len = 0
        col_letter = column_cells[0].column_letter
        for cell in column_cells:
            value = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(value))
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, 12), 50)


def _format_decimal_column(ws, col_letter: str, *, start_row: int = 2, end_row: int | None = None) -> None:
    end_row = end_row or ws.max_row
    for row in range(start_row, end_row + 1):
        ws[f"{col_letter}{row}"].number_format = "0.0000"


def _style_comparison_summary(ws) -> None:
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"
    ws["A1"] = "Platform Context Model Comparison"
    ws["A1"].font = Font(bold=True, size=16, color="1F1F1F")
    ws["A2"] = "Presentation summary for original routing model vs latest auxiliary-labeling model"
    ws["A2"].font = Font(italic=True, color="5B5B5B")
    ws["A4"].fill = SUBHEADER_FILL
    ws["B4"].fill = SUBHEADER_FILL
    ws["A4"].font = Font(bold=True)
    ws["B4"].font = Font(bold=True)
    for row in range(5, ws.max_row + 1):
        metric = str(ws[f"A{row}"].value or "")
        value_cell = ws[f"B{row}"]
        if "delta" in metric:
            value_cell.number_format = "+0.0000;-0.0000;0.0000"
        elif "count" in metric:
            value_cell.number_format = "0"
        else:
            value_cell.number_format = "0.0000"
        if "delta" in metric and isinstance(value_cell.value, (int, float)):
            value_cell.fill = GOOD_FILL if float(value_cell.value) > 0 else BAD_FILL if float(value_cell.value) < 0 else NEUTRAL_FILL
        elif "win_count" in metric:
            value_cell.fill = GOOD_FILL if "latest" in metric else BAD_FILL


def _style_main_metrics(ws) -> None:
    ws.sheet_view.showGridLines = False
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color=TEXT_LIGHT)
    for row in range(2, ws.max_row + 1):
        for col in ("B", "C", "D"):
            ws[f"{col}{row}"].number_format = "0.0000"
    ws.conditional_formatting.add(
        f"B2:D{ws.max_row}",
        ColorScaleRule(
            start_type="num",
            start_value=0.75,
            start_color="F8696B",
            mid_type="num",
            mid_value=0.88,
            mid_color="FFEB84",
            end_type="num",
            end_value=0.95,
            end_color="63BE7B",
        ),
    )


def _style_class_compare(ws) -> None:
    ws.sheet_view.showGridLines = False
    numeric_cols = [cell.column_letter for cell in ws[1] if cell.value and cell.column_letter != "A"]
    for col in numeric_cols:
        _format_decimal_column(ws, col)
    delta_col = ws.max_column
    delta_letter = ws.cell(row=1, column=delta_col).column_letter
    ws.conditional_formatting.add(
        f"{delta_letter}2:{delta_letter}{ws.max_row}",
        ColorScaleRule(
            start_type="num",
            start_value=-0.15,
            start_color="F8696B",
            mid_type="num",
            mid_value=0,
            mid_color="FFEB84",
            end_type="num",
            end_value=0.15,
            end_color="63BE7B",
        ),
    )


def _style_aux_metrics(ws) -> None:
    ws.sheet_view.showGridLines = False
    for col in ("B", "C", "D"):
        _format_decimal_column(ws, col)
    ws.conditional_formatting.add(
        f"B2:C{ws.max_row}",
        ColorScaleRule(
            start_type="num",
            start_value=0.4,
            start_color="F8696B",
            mid_type="num",
            mid_value=0.75,
            mid_color="FFEB84",
            end_type="num",
            end_value=0.95,
            end_color="63BE7B",
        ),
    )


def _style_query_win_loss(ws) -> None:
    ws.sheet_view.showGridLines = False
    outcome_col = ws.max_column
    outcome_letter = ws.cell(row=1, column=outcome_col).column_letter
    ws.conditional_formatting.add(
        f"{outcome_letter}2:{outcome_letter}{ws.max_row}",
        CellIsRule(operator="equal", formula=['"latest_better"'], fill=GOOD_FILL),
    )
    ws.conditional_formatting.add(
        f"{outcome_letter}2:{outcome_letter}{ws.max_row}",
        CellIsRule(operator="equal", formula=['"lexical_better"'], fill=BAD_FILL),
    )


def _add_dashboard_sheet(
    writer: pd.ExcelWriter,
    *,
    lexical_saved: dict,
    lexical_shared: dict,
    latest_meta: dict,
    latest_aux_summary: pd.DataFrame,
    latest_win_count: int,
    lexical_win_count: int,
) -> None:
    ws = writer.book.create_sheet("Dashboard", 0)
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = "A5"

    ws["A1"] = "Platform Context Model Comparison Dashboard"
    ws["A1"].font = Font(bold=True, size=18, color="1F1F1F")
    ws["A2"] = "Presentation view for user_query to platform_context baseline vs latest auxiliary-labeling model"
    ws["A2"].font = Font(italic=True, color="5B5B5B")

    dashboard_summary = [
        ("Shared-split original accuracy", lexical_shared["test_metrics"]["accuracy"]),
        ("Shared-split latest accuracy", latest_meta["main_head"]["test_metrics"]["accuracy"]),
        (
            "Accuracy improvement",
            latest_meta["main_head"]["test_metrics"]["accuracy"] - lexical_shared["test_metrics"]["accuracy"],
        ),
        ("Shared-split original macro F1", lexical_shared["test_metrics"]["macro_f1"]),
        ("Shared-split latest macro F1", latest_meta["main_head"]["test_metrics"]["macro_f1"]),
        (
            "Macro F1 improvement",
            latest_meta["main_head"]["test_metrics"]["macro_f1"] - lexical_shared["test_metrics"]["macro_f1"],
        ),
        ("Latest better queries", latest_win_count),
        ("Original better queries", lexical_win_count),
    ]
    ws["A4"] = "Key Summary"
    ws["A4"].font = Font(bold=True, color=TEXT_LIGHT)
    ws["A4"].fill = HEADER_FILL
    ws["B4"].fill = HEADER_FILL
    ws["B4"] = ""
    for idx, (label, value) in enumerate(dashboard_summary, start=5):
        ws[f"A{idx}"] = label
        ws[f"B{idx}"] = value
        ws[f"A{idx}"].fill = SUBHEADER_FILL if idx % 2 else PatternFill(fill_type=None)
        ws[f"B{idx}"].fill = SUBHEADER_FILL if idx % 2 else PatternFill(fill_type=None)
        ws[f"A{idx}"].border = THIN_BORDER
        ws[f"B{idx}"].border = THIN_BORDER
        ws[f"B{idx}"].number_format = "0" if "queries" in label else "+0.0000;-0.0000;0.0000" if "improvement" in label else "0.0000"

    ws["E4"] = "Main Routing Metrics"
    ws["E4"].font = Font(bold=True, color=TEXT_LIGHT)
    for col in ("E", "F", "G", "H"):
        ws[f"{col}4"].fill = HEADER_FILL
    ws["E5"], ws["F5"], ws["G5"], ws["H5"] = "Model", "Accuracy", "Macro F1", "Weighted F1"
    for col in ("E", "F", "G", "H"):
        ws[f"{col}5"].fill = SUBHEADER_FILL
        ws[f"{col}5"].font = Font(bold=True)

    main_rows = [
        ("Original Saved", lexical_saved["test_metrics"]["accuracy"], lexical_saved["test_metrics"]["macro_f1"], lexical_saved["test_metrics"]["weighted_f1"]),
        ("Original Shared Split", lexical_shared["test_metrics"]["accuracy"], lexical_shared["test_metrics"]["macro_f1"], lexical_shared["test_metrics"]["weighted_f1"]),
        ("Latest Model", latest_meta["main_head"]["test_metrics"]["accuracy"], latest_meta["main_head"]["test_metrics"]["macro_f1"], latest_meta["main_head"]["test_metrics"]["weighted_f1"]),
    ]
    for row_idx, values in enumerate(main_rows, start=6):
        for col_idx, value in enumerate(values, start=5):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.border = THIN_BORDER
            if col_idx >= 6:
                cell.number_format = "0.0000"

    ws["E11"] = "Latest Auxiliary Head Metrics"
    ws["E11"].font = Font(bold=True, color=TEXT_LIGHT)
    for col in ("E", "F", "G"):
        ws[f"{col}11"].fill = HEADER_FILL
    ws["E12"], ws["F12"], ws["G12"] = "Auxiliary Head", "Accuracy", "Macro F1"
    for col in ("E", "F", "G"):
        ws[f"{col}12"].fill = SUBHEADER_FILL
        ws[f"{col}12"].font = Font(bold=True)
    latest_aux_small = latest_aux_summary[["target", "accuracy", "macro_f1"]].copy()
    for row_idx, (_, row) in enumerate(latest_aux_small.iterrows(), start=13):
        ws.cell(row=row_idx, column=5, value=row["target"]).border = THIN_BORDER
        ws.cell(row=row_idx, column=6, value=float(row["accuracy"])).border = THIN_BORDER
        ws.cell(row=row_idx, column=7, value=float(row["macro_f1"])).border = THIN_BORDER
        ws[f"F{row_idx}"].number_format = "0.0000"
        ws[f"G{row_idx}"].number_format = "0.0000"

    ws["J4"] = "Query Win Count"
    ws["J4"].font = Font(bold=True, color=TEXT_LIGHT)
    for col in ("J", "K"):
        ws[f"{col}4"].fill = HEADER_FILL
    ws["J5"], ws["K5"] = "Model", "Count"
    for col in ("J", "K"):
        ws[f"{col}5"].fill = SUBHEADER_FILL
        ws[f"{col}5"].font = Font(bold=True)
    ws["J6"], ws["K6"] = "Latest Model", latest_win_count
    ws["J7"], ws["K7"] = "Original Model", lexical_win_count
    for row_idx in (6, 7):
        for col in ("J", "K"):
            ws[f"{col}{row_idx}"].border = THIN_BORDER
    ws["K6"].fill = GOOD_FILL
    ws["K7"].fill = BAD_FILL

    main_chart = BarChart()
    main_chart.type = "col"
    main_chart.style = 10
    main_chart.title = "Main Routing Metrics"
    main_chart.y_axis.title = "Score"
    main_chart.height = 7
    main_chart.width = 11
    data = Reference(ws, min_col=6, max_col=8, min_row=5, max_row=8)
    cats = Reference(ws, min_col=5, min_row=6, max_row=8)
    main_chart.add_data(data, titles_from_data=True)
    main_chart.set_categories(cats)
    main_chart.legend.position = "r"
    ws.add_chart(main_chart, "A15")

    aux_chart = BarChart()
    aux_chart.type = "bar"
    aux_chart.style = 11
    aux_chart.title = "Latest Auxiliary Head Metrics"
    aux_chart.x_axis.title = "Score"
    aux_chart.height = 8
    aux_chart.width = 11
    aux_data = Reference(ws, min_col=6, max_col=7, min_row=12, max_row=12 + len(latest_aux_small))
    aux_cats = Reference(ws, min_col=5, min_row=13, max_row=12 + len(latest_aux_small))
    aux_chart.add_data(aux_data, titles_from_data=True)
    aux_chart.set_categories(aux_cats)
    aux_chart.legend.position = "r"
    ws.add_chart(aux_chart, "J10")

    pie_chart = PieChart()
    pie_chart.title = "Query-level Wins"
    pie_labels = Reference(ws, min_col=10, min_row=6, max_row=7)
    pie_data = Reference(ws, min_col=11, min_row=5, max_row=7)
    pie_chart.add_data(pie_data, titles_from_data=True)
    pie_chart.set_categories(pie_labels)
    pie_chart.height = 6
    pie_chart.width = 8
    ws.add_chart(pie_chart, "J20")

    for col_letter, width in {
        "A": 34,
        "B": 14,
        "E": 24,
        "F": 12,
        "G": 12,
        "H": 14,
        "J": 20,
        "K": 10,
    }.items():
        ws.column_dimensions[col_letter].width = width

    for row in ws.iter_rows():
        for cell in row:
            cell.alignment = Alignment(vertical="center", wrap_text=True)


def _build_original_model_workbook() -> Path:
    metadata = _read_json(BASE_DIR / "training_metadata.json")
    shared_split = _read_json(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/comparison_metadata.json")
    out_path = _writable_output_path(OUTPUT_DIR / "original_user_query_platform_context_model.xlsx")

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        summary_row = 0
        summary = pd.DataFrame(
            [
                ["model_name", "Original user_query to platform_context model"],
                ["model_family", metadata["model_family"]],
                ["created_at_utc", metadata["created_at_utc"]],
                ["dataset_csv", metadata["dataset_csv"]],
                ["training_input_columns", ", ".join(metadata["training_input_columns"])],
                ["training_target_column", metadata["training_target_column"]],
                ["filtered_rows", metadata["dataset_summary"]["filtered_rows"]],
                ["num_classes", metadata["dataset_summary"]["num_classes"]],
            ],
            columns=["field", "value"],
        )
        summary_row = _write_table(writer, "Summary", summary, summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("saved_test_metrics", metadata["test_metrics"]), summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("saved_validation_metrics", metadata["validation_metrics"]), summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("shared_split_test_metrics", shared_split["test_metrics"]), summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("best_params", metadata["best_params"]), summary_row)
        _write_table(writer, "Summary", pd.DataFrame([metadata["dataset_summary"]["class_counts"]]), summary_row)

        _write_table(writer, "Split_Summary", _read_csv(BASE_DIR / "split_summary.csv"))
        _write_table(writer, "Saved_Test_Report", _read_csv(BASE_DIR / "test_classification_report.csv"))
        _write_table(writer, "Saved_Val_Report", _read_csv(BASE_DIR / "validation_classification_report.csv"))
        _write_table(writer, "Saved_Test_Confusion", _read_csv(BASE_DIR / "test_confusion_matrix.csv"))
        _write_table(writer, "Saved_Test_Preds", _read_csv(BASE_DIR / "test_predictions.csv"))
        _write_table(writer, "Saved_Val_Preds", _read_csv(BASE_DIR / "validation_predictions.csv"))
        _write_table(writer, "SharedSplit_Report", _read_csv(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/test_classification_report.csv"))
        _write_table(writer, "SharedSplit_Preds", _read_csv(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/test_predictions.csv"))

        for sheet in writer.book.sheetnames:
            _autosize_sheet(writer, sheet)

    return out_path


def _build_latest_model_workbook() -> Path:
    model_dir = BASE_DIR / "schema_v2_experiment/master_label_embedding_multitask_v2"
    metadata = _read_json(model_dir / "training_metadata.json")
    out_path = _writable_output_path(OUTPUT_DIR / "latest_aux_labeling_model.xlsx")

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        summary_row = 0
        summary = pd.DataFrame(
            [
                ["model_name", "Latest auxiliary-labeling multitask model"],
                ["schema_version", metadata["schema_version"]],
                ["created_at_utc", metadata["created_at_utc"]],
                ["dataset_csv", metadata["dataset_csv"]],
                ["embedding_backend_type", metadata["embedding_backend"]["type"]],
                ["main_target", metadata["main_target"]],
                ["aux_targets", ", ".join(metadata["aux_targets"])],
                ["filtered_rows", metadata["dataset_summary"]["filtered_rows"]],
                ["num_main_classes", metadata["dataset_summary"]["num_main_classes"]],
            ],
            columns=["field", "value"],
        )
        summary_row = _write_table(writer, "Summary", summary, summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("main_test_metrics", metadata["main_head"]["test_metrics"]), summary_row)
        summary_row = _write_table(writer, "Summary", _dict_items_df("main_validation_metrics", metadata["main_head"]["validation_metrics"]), summary_row)
        summary_row = _write_table(writer, "Summary", pd.DataFrame([metadata["dataset_summary"]["main_class_counts"]]), summary_row)

        _write_table(writer, "Split_Summary", _read_csv(model_dir / "split_summary.csv"))
        _write_table(writer, "Main_Test_Report", _read_csv(model_dir / "test_classification_report.csv"))
        _write_table(writer, "Main_Val_Report", _read_csv(model_dir / "validation_classification_report.csv"))
        _write_table(writer, "Main_Test_Confusion", _read_csv(model_dir / "test_confusion_matrix.csv"))
        _write_table(writer, "Main_Test_Preds", _read_csv(model_dir / "test_predictions.csv"))
        _write_table(writer, "Main_Val_Preds", _read_csv(model_dir / "validation_predictions.csv"))
        _write_table(writer, "Aux_Metrics_Summary", _read_csv(model_dir / "test_aux_metrics_summary.csv"))
        _write_table(writer, "Aux_Test_Preds", _read_csv(model_dir / "test_predictions_aux_targets.csv"))
        _write_table(writer, "Aux_Val_Preds", _read_csv(model_dir / "validation_predictions_aux_targets.csv"))

        aux_report_map = {
            "Aux_PrimaryIntent": "test_classification_report_primary_intent.csv",
            "Aux_InstrumentFamily": "test_classification_report_instrument_family.csv",
            "Aux_MeasurementParam": "test_classification_report_measurement_parameter.csv",
            "Aux_TimeScope": "test_classification_report_time_scope.csv",
            "Aux_LocationScope": "test_classification_report_location_scope_type.csv",
            "Aux_ThresholdFamily": "test_classification_report_threshold_family.csv",
        }
        for sheet_name, file_name in aux_report_map.items():
            _write_table(writer, sheet_name, _read_csv(model_dir / file_name))

        for sheet in writer.book.sheetnames:
            _autosize_sheet(writer, sheet)

    return out_path


def _build_comparison_workbook() -> Path:
    lexical_saved = _read_json(BASE_DIR / "training_metadata.json")
    lexical_shared = _read_json(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/comparison_metadata.json")
    latest_meta = _read_json(BASE_DIR / "schema_v2_experiment/master_label_embedding_multitask_v2/training_metadata.json")
    latest_aux_summary = _read_csv(BASE_DIR / "schema_v2_experiment/master_label_embedding_multitask_v2/test_aux_metrics_summary.csv")
    lexical_shared_report = _read_csv(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/test_classification_report.csv")
    latest_report = _read_csv(BASE_DIR / "schema_v2_experiment/master_label_embedding_multitask_v2/test_classification_report.csv")
    lex_preds = _read_csv(BASE_DIR / "comparison_artifacts/lexical_on_v2_split/test_predictions.csv")
    emb_preds = _read_csv(BASE_DIR / "schema_v2_experiment/master_label_embedding_multitask_v2/test_predictions.csv")
    merged = lex_preds.merge(
        emb_preds[["source_query_id", "predicted_platform_context"]],
        on="source_query_id",
        suffixes=("_lexical", "_latest"),
    )
    merged["lexical_correct"] = merged["true_platform_context"] == merged["predicted_platform_context_lexical"]
    merged["latest_correct"] = merged["true_platform_context"] == merged["predicted_platform_context_latest"]

    better = merged[(~merged["lexical_correct"]) & (merged["latest_correct"])].copy()
    better["comparison_outcome"] = "latest_better"
    worse = merged[(merged["lexical_correct"]) & (~merged["latest_correct"])].copy()
    worse["comparison_outcome"] = "lexical_better"
    win_loss = pd.concat([better, worse], ignore_index=True)

    class_compare = lexical_shared_report.merge(latest_report, on="label", suffixes=("_lexical_shared", "_latest"))
    latest_aux_summary = latest_aux_summary.copy()
    for col in ("accuracy", "macro_f1", "weighted_f1"):
        latest_aux_summary[col] = pd.to_numeric(latest_aux_summary[col], errors="coerce")
    for col in class_compare.columns:
        if col != "label":
            class_compare[col] = pd.to_numeric(class_compare[col], errors="coerce")
    class_compare["f1_delta_latest_minus_lexical"] = (
        class_compare["f1-score_latest"] - class_compare["f1-score_lexical_shared"]
    )

    main_compare = pd.DataFrame(
        [
            {
                "model": "Original Saved",
                "accuracy": lexical_saved["test_metrics"]["accuracy"],
                "macro_f1": lexical_saved["test_metrics"]["macro_f1"],
                "weighted_f1": lexical_saved["test_metrics"]["weighted_f1"],
            },
            {
                "model": "Original Shared Split",
                "accuracy": lexical_shared["test_metrics"]["accuracy"],
                "macro_f1": lexical_shared["test_metrics"]["macro_f1"],
                "weighted_f1": lexical_shared["test_metrics"]["weighted_f1"],
            },
            {
                "model": "Latest Model",
                "accuracy": latest_meta["main_head"]["test_metrics"]["accuracy"],
                "macro_f1": latest_meta["main_head"]["test_metrics"]["macro_f1"],
                "weighted_f1": latest_meta["main_head"]["test_metrics"]["weighted_f1"],
            },
        ]
    )
    out_path = _writable_output_path(OUTPUT_DIR / "platform_context_model_comparison.xlsx")

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        summary = pd.DataFrame(
            [
                ["original_saved_accuracy", lexical_saved["test_metrics"]["accuracy"]],
                ["original_saved_macro_f1", lexical_saved["test_metrics"]["macro_f1"]],
                ["latest_accuracy", latest_meta["main_head"]["test_metrics"]["accuracy"]],
                ["latest_macro_f1", latest_meta["main_head"]["test_metrics"]["macro_f1"]],
                ["shared_split_original_accuracy", lexical_shared["test_metrics"]["accuracy"]],
                ["shared_split_original_macro_f1", lexical_shared["test_metrics"]["macro_f1"]],
                ["shared_split_latest_accuracy", latest_meta["main_head"]["test_metrics"]["accuracy"]],
                ["shared_split_latest_macro_f1", latest_meta["main_head"]["test_metrics"]["macro_f1"]],
                ["shared_split_accuracy_delta", latest_meta["main_head"]["test_metrics"]["accuracy"] - lexical_shared["test_metrics"]["accuracy"]],
                ["shared_split_macro_f1_delta", latest_meta["main_head"]["test_metrics"]["macro_f1"] - lexical_shared["test_metrics"]["macro_f1"]],
                ["win_count_latest", int(len(better))],
                ["win_count_lexical", int(len(worse))],
            ],
            columns=["metric", "value"],
        )
        _write_table(writer, "Summary", summary, startrow=3)
        _write_table(writer, "Main_Metrics", main_compare)
        _write_table(writer, "Class_Level_Compare", class_compare)
        _write_table(writer, "Latest_Aux_Metrics", latest_aux_summary)
        _write_table(writer, "Query_Win_Loss", win_loss)

        for sheet in writer.book.sheetnames:
            _autosize_sheet(writer, sheet)
        _style_comparison_summary(writer.book["Summary"])
        _style_main_metrics(writer.book["Main_Metrics"])
        _style_class_compare(writer.book["Class_Level_Compare"])
        _style_aux_metrics(writer.book["Latest_Aux_Metrics"])
        _style_query_win_loss(writer.book["Query_Win_Loss"])
        _add_dashboard_sheet(
            writer,
            lexical_saved=lexical_saved,
            lexical_shared=lexical_shared,
            latest_meta=latest_meta,
            latest_aux_summary=latest_aux_summary,
            latest_win_count=int(len(better)),
            lexical_win_count=int(len(worse)),
        )

    return out_path


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        _build_original_model_workbook(),
        _build_latest_model_workbook(),
        _build_comparison_workbook(),
    ]
    for path in outputs:
        print(path)


if __name__ == "__main__":
    main()
