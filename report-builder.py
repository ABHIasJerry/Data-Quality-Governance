"""
generate_report.py
------------------
Reads a CSV file of test-execution results into a pandas DataFrame and
dynamically builds the "Test Execution Report" HTML page (same look and
feel as the original static report), with the summary numbers, the
pass/fail pie chart, and every table row generated from the DataFrame
instead of being hard-coded.

Usage:
    python generate_report.py [path_to_csv] [path_to_output_html]

Defaults:
    csv_path    = "test_results.csv"
    output_path = "report_final.html"

Expected CSV columns:
    ID, Module, Test Case, Status, Browser, Duration (s), Assignee

"Status" values are matched case-insensitively; anything starting with
"pass" counts as a pass, everything else counts as a fail.
"""

import sys
import math
import html
import pandas as pd


def build_pie_wedge_path(pass_pct):
    """Return the SVG <path> 'd' attribute for the PASS wedge of a two-slice
    pie chart, drawn on a unit circle centered at (0, 0), starting at angle 0
    (3 o'clock) and sweeping clockwise. `pass_pct` is a value in [0, 1]."""
    if pass_pct <= 0:
        return None  # no pass wedge to draw
    if pass_pct >= 1:
        return None  # full circle -> just draw the base circle, no wedge needed

    angle = 2 * math.pi * pass_pct
    x_end = math.cos(angle)
    y_end = -math.sin(angle)  # SVG y-axis points down
    large_arc_flag = 1 if pass_pct > 0.5 else 0

    return (
        f"M 1 0 A 1 1 0 {large_arc_flag} 1 {x_end:.5f} {y_end:.5f} L 0 0 Z"
    )


def build_rows_html(df):
    """Build the <tbody> rows for the detailed results table from the
    DataFrame, one <tr> per row, coloring the Status cell."""
    columns = ["ID", "Module", "Test Case", "Status", "Browser",
               "Duration (s)", "Assignee"]

    rows_html = []
    for _, row in df.iterrows():
        status_raw = str(row.get("Status", "")).strip()
        is_pass = status_raw.lower().startswith("pass")
        status_class = "text-success fw-bold" if is_pass else "text-danger fw-bold"

        cells = []
        for col in columns:
            value = row.get(col, "")
            value = "" if pd.isna(value) else str(value)
            value = html.escape(value)
            if col == "Status":
                cells.append(f'<td class="{status_class}">{value}</td>')
            else:
                cells.append(f"<td>{value}</td>")

        rows_html.append(f"<tr>{''.join(cells)}</tr>")

    return "\n".join(rows_html)


def build_pie_svg(pass_count, fail_count):
    total = pass_count + fail_count
    pass_pct = (pass_count / total) if total else 0

    wedge_path = build_pie_wedge_path(pass_pct)
    if total == 0:
        # No data at all -> neutral grey circle
        return (
            '<svg width="150" height="150" viewBox="-1.1 -1.1 2.2 2.2" '
            'style="transform: rotate(-90deg);">'
            '<circle cx="0" cy="0" r="1" fill="#adb5bd" />'
            "</svg>"
        )

    # Base circle is the FAIL color; PASS wedge is drawn on top of it.
    base_circle = '<circle cx="0" cy="0" r="1" fill="#dc3545" />'
    if pass_pct >= 1:
        # 100% pass -> just make the whole circle green
        base_circle = '<circle cx="0" cy="0" r="1" fill="#198754" />'
        wedge = ""
    elif wedge_path is None:
        # 0% pass -> circle stays red, no wedge
        wedge = ""
    else:
        wedge = f'<path d="{wedge_path}" fill="#198754" />'

    return (
        '<svg width="150" height="150" viewBox="-1.1 -1.1 2.2 2.2" '
        'style="transform: rotate(-90deg);">'
        f"{base_circle}"
        f"{wedge}"
        "</svg>"
    )


def build_html(df):
    total_tests = len(df)
    status_series = df.get("Status", pd.Series(dtype=str)).astype(str).str.strip()
    pass_count = int(status_series.str.lower().str.startswith("pass").sum())
    fail_count = total_tests - pass_count

    rows_html = build_rows_html(df)
    pie_svg = build_pie_svg(pass_count, fail_count)

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Test Execution Report</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
    <style>
        body {{ background-color: #f8f9fa; color: #333; }}
        .header-bg {{ background-color: #2c3e50; color: white; padding: 20px 0; }}
        .logo-placeholder {{ background-color: #ecf0f1; width: 60px; height: 60px; display: flex; align-items: center; justify-content: center; font-weight: bold; border-radius: 5px; color: #2c3e50; }}
        .footer {{ margin-top: 50px; padding: 20px; background-color: #e9ecef; text-align: center; font-size: 0.9rem; }}
        .card {{ box-shadow: 0 4px 6px rgba(0,0,0,0.1); border: none; padding: 20px; }}
        .table-custom thead {{ background-color: #34495e; color: white; }}
        .table {{ width: 100% !important; margin-bottom: 0; }}
        .table th, .table td {{ padding: 15px !important; }}
        .summary-card {{ height: 100%; display: flex; flex-direction: column; }}
    </style>
</head>
<body>

    <header class="header-bg">
        <div class="container-fluid px-5 d-flex align-items-center justify-content-between">
            <div class="d-flex align-items-center gap-3">
                <div class="logo-placeholder">LOGO</div>
                <h1>Company Name</h1>
            </div>
            <h2>Test Execution Report</h2>
        </div>
    </header>

    <main class="container-fluid px-5 my-5">
        <div class="row mb-5 g-4">
            <div class="col-md-8">
                <div class="card summary-card">
                    <h3>Summary</h3>
                    <table class="table table-bordered table-striped">
                        <thead class="table-custom"><tr><th>Metric</th><th>Value</th></tr></thead>
                        <tbody>
                            <tr><td>Total Tests</td><td>{total_tests}</td></tr>
                            <tr><td>Pass Count</td><td>{pass_count}</td></tr>
                            <tr><td>Fail Count</td><td>{fail_count}</td></tr>
                        </tbody>
                    </table>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card h-100 text-center d-flex align-items-center justify-content-center">
                    <h3>Distribution</h3>
                    {pie_svg}
                    <p class="small text-muted mt-2">Pass ({pass_count}) / Fail ({fail_count})</p>
                </div>
            </div>
        </div>

        <section class="mb-5">
            <div class="d-flex justify-content-between align-items-center mb-3">
                <h3>Detailed Results</h3>
                <button class="btn btn-primary" type="button" data-bs-toggle="collapse" data-bs-target="#detailsTable" aria-expanded="true">
                    Toggle Details
                </button>
            </div>
            <div class="collapse show" id="detailsTable">
                <div class="card">
                    <table class="table table-hover table-bordered">
                        <thead class="table-custom">
                            <tr>
                                <th>ID</th><th>Module</th><th>Test Case</th><th>Status</th>
                                <th>Browser</th><th>Duration (s)</th><th>Assignee</th>
                            </tr>
                        </thead>
                        <tbody>
{rows_html}
                        </tbody>
                    </table>
                </div>
            </div>
        </section>
    </main>

    <footer class="footer">
        <p>&copy; 2026 Company Name. All rights reserved.</p>
    </footer>

</body>
</html>"""
    return html_doc


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "test_results.csv"
    output_path = sys.argv[2] if len(sys.argv) > 2 else "report_final.html"

    df = pd.read_csv(csv_path, dtype={"ID": str})
    html_doc = build_html(df)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_doc)

    print(f"Read {len(df)} rows from '{csv_path}'.")
    print(f"Report written to '{output_path}'.")


if __name__ == "__main__":
    main()
