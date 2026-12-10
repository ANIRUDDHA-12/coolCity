import io
import logging
from fpdf import FPDF
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

# DRY import from existing optimize route
from app.routes.optimize import optimize_interventions, OptimizeRequest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/report", tags=["report"])


class PDFReport(FPDF):
    """Custom FPDF class providing standardized header and footer."""

    def footer(self):
        # Position 15 mm from bottom
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        # Methodology note and page number
        self.cell(
            0,
            5,
            "Methodology Note: Impact metrics are derived from validated OLS coefficients (2.48 degC / unit "
            "impervious reduction, 95% CI: 1.14 to 3.83) scaled to standardized 1-hectare (10,000 sqm) units.",
            align="C",
            new_x="LMARGIN",
            new_y="NEXT"
        )
        self.cell(0, 5, f"Page {self.page_no()}", align="R")


@router.get("/{budget}")
def generate_budget_report(budget: float, request: Request):
    if budget <= 0:
        raise HTTPException(status_code=422, detail="Budget must be greater than zero.")

    # 1. Execute optimization using existing DRY logic
    payload = OptimizeRequest(budget=budget)
    try:
        opt_result = optimize_interventions(payload, request)
    except HTTPException:
        # Re-raise standard FastAPI HTTPExceptions (e.g. 400 Infeasible budget)
        raise
    except Exception as e:
        logger.error(f"Optimization execution failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate optimization plan: {str(e)}")

    # 2. Build the PDF document in-memory
    pdf = PDFReport(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    # Title Header
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(30, 58, 138)  # Primary Navy Blue
    pdf.cell(0, 10, "CoolCity AI - Optimized Urban Heat Mitigation Plan", new_x="LMARGIN", new_y="NEXT", align="L")
    pdf.ln(3)

    # Executive Summary Box
    pdf.set_fill_color(243, 244, 246)  # Light gray fill
    pdf.set_draw_color(209, 213, 219)  # Subtle border
    pdf.rect(15, pdf.get_y(), 180, 24, style="DF")

    pdf.set_xy(18, pdf.get_y() + 2)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(17, 24, 39)
    pdf.cell(0, 6, "EXECUTIVE SUMMARY", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(18)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(60, 5, f"Target Budget: Rs. {budget:,.2f}", align="L")
    pdf.cell(60, 5, f"Total Allocated: Rs. {opt_result.total_allocated:,.2f}", align="L")
    pdf.cell(60, 5, f"Diversity Status: Feasible ({opt_result.cluster_coverage} Clusters Covered)", align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)

    # Section Title
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(30, 58, 138)
    pdf.cell(0, 8, "Selected Ward Interventions (1-Hectare Standard Units with 95% CI)", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # Table Header Definition
    # Columns: Ward Name (35), Intervention (40), Cost (28), Cooling with 95% CI (45), Pop Benefited (32) = 180mm
    cols = [
        {"name": "Ward Name", "width": 35, "align": "L"},
        {"name": "Intervention", "width": 40, "align": "L"},
        {"name": "Cost (Rs)", "width": 28, "align": "R"},
        {"name": "Cooling (C) [95% CI]", "width": 45, "align": "R"},
        {"name": "Pop. Benefited", "width": 32, "align": "R"},
    ]

    def render_table_header():
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(229, 231, 235)  # Header Gray
        pdf.set_text_color(17, 24, 39)
        pdf.set_draw_color(209, 213, 219)
        for col in cols:
            pdf.cell(col["width"], 7, col["name"], border=1, fill=True, align=col["align"])
        pdf.ln()

    render_table_header()

    # Table Body Rows
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(31, 41, 55)

    for ward in opt_result.selected_wards:
        # Check if row will cause page break to re-render header
        if pdf.get_y() > 250:
            pdf.add_page()
            render_table_header()
            pdf.set_font("Helvetica", "", 8)
            pdf.set_text_color(31, 41, 55)

        intervention_display = ward.chosen_intervention.replace("_", " ").title()
        cost_display = f"{ward.cost:,.0f}"
        cooling_display = f"{ward.predicted_cooling:.3f} [{ward.cooling_ci_low:.3f}, {ward.cooling_ci_high:.3f}]"
        pop_display = f"{int(ward.population_benefited):,}"

        pdf.cell(cols[0]["width"], 6, str(ward.ward_name)[:20], border=1, align=cols[0]["align"])
        pdf.cell(cols[1]["width"], 6, intervention_display[:22], border=1, align=cols[1]["align"])
        pdf.cell(cols[2]["width"], 6, cost_display, border=1, align=cols[2]["align"])
        pdf.cell(cols[3]["width"], 6, cooling_display, border=1, align=cols[3]["align"])
        pdf.cell(cols[4]["width"], 6, pop_display, border=1, align=cols[4]["align"])
        pdf.ln()

    # 3. Stream from Memory (Zero Disk I/O)
    raw_pdf = pdf.output()
    pdf_bytes = bytes(raw_pdf) if isinstance(raw_pdf, (bytes, bytearray)) else raw_pdf.encode("latin-1")
    buffer = io.BytesIO(pdf_bytes)
    buffer.seek(0)

    filename = f"CoolCity_Plan_{int(budget)}.pdf"
    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
