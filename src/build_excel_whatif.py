"""Build excel/winback_what_if.xlsx from the live churn predictions.

Every result cell is an Excel formula, so changing an input (win-back rate, discount,
contact cost, which tiers to target) updates the whole workbook.

Run:  python -m src.build_excel_whatif     (after notebook 03 has filled churn_predictions)
"""
import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src.config import ROOT, get_engine

OUT = ROOT / "excel" / "winback_what_if.xlsx"
LIVE_CUTOFF = "2011-12-10"

F = "Arial"
BLUE = Font(name=F, color="0000FF")
BLACK = Font(name=F)
GREEN = Font(name=F, color="008000")
BOLD = Font(name=F, bold=True)
TITLE = Font(name=F, bold=True, size=14)
HEAD = Font(name=F, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
YELLOW = PatternFill("solid", fgColor="FFFF00")
TOTAL_FILL = PatternFill("solid", fgColor="E7ECF5")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
GBP = '£#,##0;(£#,##0);-'
PCT = '0.0%;(0.0%);-'
INT = '#,##0;(#,##0);-'


def header(ws, row, labels, col=1):
    for i, text in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=text)
        c.font, c.fill, c.border = HEAD, HEAD_FILL, BOX
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")


def load_data() -> pd.DataFrame:
    sql = f"""
        SELECT p.customer_id, COALESCE(r.segment, 'Not scored') AS segment,
               p.churn_probability::FLOAT AS churn_probability, p.risk_tier,
               GREATEST(f.total_spend, 0)::FLOAT / 4 AS value_90d
        FROM churn_predictions p
        JOIN churn_features f USING (customer_id, cutoff_date)
        LEFT JOIN customer_rfm r USING (customer_id)
        WHERE p.cutoff_date = '{LIVE_CUTOFF}'
        ORDER BY p.churn_probability * GREATEST(f.total_spend, 0) DESC
    """
    return pd.read_sql(sql, get_engine())


def build(df: pd.DataFrame) -> None:
    wb = Workbook()

    # ------------------------------------------------------------------ Inputs
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = "Win-back campaign: what-if model"
    ws["A1"].font = TITLE
    ws["A2"] = (f"Customers scored on {LIVE_CUTOFF} by the churn model (notebook 03). "
                "Change the yellow cells; everything else recalculates.")
    ws["A2"].font = BLACK
    header(ws, 4, ["Input", "Value", "What it means"])
    inputs = [
        ("Win-back rate", 0.20, PCT,
         "Share of real churners who come back because of the offer. Assumption, not a result."),
        ("Discount on next order", 0.15, PCT,
         "Discount given to everyone contacted who orders. Customers who would have stayed anyway also use it."),
        ("Contact cost per customer (£)", 0, GBP,
         "Cost of sending the offer (email, call). 0 for email-only."),
    ]
    for i, (label, val, fmt, note) in enumerate(inputs, start=5):
        ws.cell(row=i, column=1, value=label).font = BLACK
        c = ws.cell(row=i, column=2, value=val)
        c.font, c.fill, c.number_format, c.border = BLUE, YELLOW, fmt, BOX
        c.comment = Comment("Assumption set by the analyst. Change to test scenarios.", "analyst")
        ws.cell(row=i, column=3, value=note).font = BLACK
    ws["A9"] = "Break-even churn probability"
    ws["A9"].font = BOLD
    ws["B9"] = "=IFERROR(B6/(B6+B5*(1-B6)),0)"
    ws["B9"].number_format = PCT
    ws["B9"].font = BOLD
    ws["C9"] = "Contact a customer only if their churn probability is above this (ignoring contact cost)."
    ws["A11"] = "How to read this workbook"
    ws["A11"].font = BOLD
    legend = [
        "Blue text on yellow = inputs you can change. Black = formulas. Green = values pulled from another sheet.",
        "Risk Tiers: totals per tier, and a Yes/No switch for which tiers to target.",
        "Sensitivity: net value for different win-back rates and discounts, for the tiers set to Yes.",
        "Customer List: one row per active customer, with expected value if contacted.",
        "value_90d = the customer's average 90-day spend over the past year (total spend / 4).",
        "Revenue at risk = churn probability x value_90d.",
    ]
    for i, text in enumerate(legend, start=12):
        ws.cell(row=i, column=1, value=f"- {text}").font = BLACK
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 95

    # ------------------------------------------------------------ Customer List
    cl = wb.create_sheet("Customer List")
    cols = ["customer_id", "rfm_segment", "churn_probability", "risk_tier", "value_90d (£)",
            "revenue_at_risk (£)", "value if they stay (£)", "expected net if contacted (£)",
            "worth contacting?"]
    header(cl, 1, cols)
    n = len(df)
    for r, row in enumerate(df.itertuples(index=False), start=2):
        cl.cell(row=r, column=1, value=int(row.customer_id))
        cl.cell(row=r, column=2, value=row.segment)
        cl.cell(row=r, column=3, value=round(row.churn_probability, 4)).number_format = PCT
        cl.cell(row=r, column=4, value=row.risk_tier)
        cl.cell(row=r, column=5, value=round(row.value_90d, 2)).number_format = GBP
        cl.cell(row=r, column=6, value=f"=C{r}*E{r}").number_format = GBP
        cl.cell(row=r, column=7, value=f"=(1-C{r})*E{r}").number_format = GBP
        cl.cell(row=r, column=8,
                value=f"=Inputs!$B$5*(1-Inputs!$B$6)*F{r}-Inputs!$B$6*G{r}-Inputs!$B$7"
                ).number_format = GBP
        cl.cell(row=r, column=9, value=f'=IF(H{r}>0,"Yes","No")')
        for c in range(1, 10):
            cl.cell(row=r, column=c).font = BLACK
    last = n + 1
    cl.freeze_panes = "A2"
    cl.auto_filter.ref = f"A1:I{last}"
    for i, w in enumerate([12, 18, 12, 10, 13, 15, 15, 17, 12], start=1):
        cl.column_dimensions[get_column_letter(i)].width = w
    cl.row_dimensions[1].height = 32

    # --------------------------------------------------------------- Risk Tiers
    rt = wb.create_sheet("Risk Tiers", 1)
    rt["A1"] = "Risk tiers and campaign value"
    rt["A1"].font = TITLE
    rt["A2"] = ("Tiers: High = probability 70%+, Medium = above the model's break-even (47%), Low = the rest. "
                "Set 'Target?' to Yes or No.")
    cols = ["Risk tier", "Customers", "Avg churn probability", "Revenue at risk (£)",
            "Value if they stay (£)", "Target?", "Revenue protected (£)", "Discount given away (£)",
            "Contact cost (£)", "Net value (£)"]
    header(rt, 4, cols)
    rng = lambda col: f"'Customer List'!${col}$2:${col}${last}"
    dv = DataValidation(type="list", formula1='"Yes,No"', allow_blank=False)
    rt.add_data_validation(dv)
    for i, (tier, target) in enumerate([("High", "Yes"), ("Medium", "Yes"), ("Low", "No")], start=5):
        rt.cell(row=i, column=1, value=tier).font = BOLD
        rt.cell(row=i, column=2, value=f'=COUNTIF({rng("D")},A{i})').number_format = INT
        rt.cell(row=i, column=3, value=f'=IFERROR(AVERAGEIF({rng("D")},A{i},{rng("C")}),0)').number_format = PCT
        rt.cell(row=i, column=4, value=f'=SUMIF({rng("D")},A{i},{rng("F")})').number_format = GBP
        rt.cell(row=i, column=5, value=f'=SUMIF({rng("D")},A{i},{rng("G")})').number_format = GBP
        for c in range(2, 6):
            rt.cell(row=i, column=c).font = GREEN
        t = rt.cell(row=i, column=6, value=target)
        t.font, t.fill, t.alignment = BLUE, YELLOW, Alignment(horizontal="center")
        dv.add(t)
        rt.cell(row=i, column=7, value=f'=IF(F{i}="Yes",Inputs!$B$5*(1-Inputs!$B$6)*D{i},0)').number_format = GBP
        rt.cell(row=i, column=8, value=f'=IF(F{i}="Yes",Inputs!$B$6*E{i},0)').number_format = GBP
        rt.cell(row=i, column=9, value=f'=IF(F{i}="Yes",Inputs!$B$7*B{i},0)').number_format = GBP
        rt.cell(row=i, column=10, value=f"=G{i}-H{i}-I{i}").number_format = GBP
    rt["A8"] = "Total"
    for c, fmt in zip(range(2, 11), [INT, None, GBP, GBP, None, GBP, GBP, GBP, GBP]):
        col = get_column_letter(c)
        if fmt:
            rt.cell(row=8, column=c, value=f"=SUM({col}5:{col}7)").number_format = fmt
    rt["C8"] = f'=IFERROR(AVERAGE({rng("C")}),0)'
    rt["C8"].number_format = PCT
    rt["F8"] = '=COUNTIF(F5:F7,"Yes")&" tiers"'
    for c in range(1, 11):
        rt.cell(row=8, column=c).font = BOLD
        rt.cell(row=8, column=c).fill = TOTAL_FILL

    rt["A10"] = "Targeted customers"
    rt["B10"] = '=SUMIF(F5:F7,"Yes",B5:B7)'
    rt["B10"].number_format = INT
    rt["A11"] = "Customer-level rule instead (contact only where expected net > 0)"
    rt["A11"].font = BOLD
    rt["A12"] = "Customers worth contacting"
    rt["B12"] = f'=COUNTIF({rng("I")},"Yes")'
    rt["B12"].number_format = INT
    rt["A13"] = "Net value of that list (£)"
    rt["B13"] = f'=SUMIF({rng("I")},"Yes",{rng("H")})'
    rt["B13"].number_format = GBP
    for ref in ["B10", "B12", "B13"]:
        rt[ref].font = BLACK
    rt["A15"] = ("Revenue protected = win-back rate x (1 - discount) x revenue at risk. "
                 "Discount given away = discount x value of customers who would have stayed anyway.")
    rt["A15"].font = Font(name=F, italic=True, color="595959")
    rt.column_dimensions["A"].width = 30
    for c in range(2, 11):
        rt.column_dimensions[get_column_letter(c)].width = 15
    rt.row_dimensions[4].height = 32

    # -------------------------------------------------------------- Sensitivity
    se = wb.create_sheet("Sensitivity", 2)
    se["A1"] = "Net value (£) of targeting the tiers set to Yes"
    se["A1"].font = TITLE
    se["A2"] = "Rows: win-back rate. Columns: discount. Uses the contact cost from Inputs."
    se["A4"] = "Win-back rate \\ Discount"
    se["A4"].font = BOLD
    discounts = [0.05, 0.10, 0.15, 0.20, 0.25]
    rates = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40]
    for j, d in enumerate(discounts, start=2):
        c = se.cell(row=4, column=j, value=d)
        c.font, c.number_format, c.fill = BLUE, PCT, YELLOW
    # targeted totals helper (columns I:K)
    se["I3"] = "Targeted totals (from Risk Tiers)"
    se["I3"].font = BOLD
    for k, (label, formula, fmt) in enumerate([
        ("Revenue at risk", "=SUMIF('Risk Tiers'!F5:F7,\"Yes\",'Risk Tiers'!D5:D7)", GBP),
        ("Value if they stay", "=SUMIF('Risk Tiers'!F5:F7,\"Yes\",'Risk Tiers'!E5:E7)", GBP),
        ("Customers", "=SUMIF('Risk Tiers'!F5:F7,\"Yes\",'Risk Tiers'!B5:B7)", INT),
    ], start=4):
        se.cell(row=k, column=9, value=label).font = BLACK
        c = se.cell(row=k, column=10, value=formula)
        c.font, c.number_format = GREEN, fmt
    for i, rate in enumerate(rates, start=5):
        c = se.cell(row=i, column=1, value=rate)
        c.font, c.number_format, c.fill = BLUE, PCT, YELLOW
        for j in range(2, 2 + len(discounts)):
            col = get_column_letter(j)
            cell = se.cell(row=i, column=j,
                           value=f"=$A{i}*(1-{col}$4)*$J$4-{col}$4*$J$5-Inputs!$B$7*$J$6")
            cell.number_format, cell.font, cell.border = GBP, BLACK, BOX
    end_row = 4 + len(rates)
    se.conditional_formatting.add(
        f"B5:F{end_row}",
        ColorScaleRule(start_type="min", start_color="F8696B", mid_type="num", mid_value=0,
                       mid_color="FFFFFF", end_type="max", end_color="63BE7B"))
    se.cell(row=end_row + 2, column=1,
            value="Green = the campaign makes money, red = it loses money. Change the blue numbers to test other values."
            ).font = Font(name=F, italic=True, color="595959")
    se.column_dimensions["A"].width = 26
    for c in range(2, 7):
        se.column_dimensions[get_column_letter(c)].width = 13
    se.column_dimensions["I"].width = 20
    se.column_dimensions["J"].width = 14

    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None and cell.font.name != F:
                    cell.font = Font(name=F, bold=cell.font.bold, italic=cell.font.italic,
                                     color=cell.font.color, size=cell.font.size)
    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"Saved {OUT} with {n:,} customers")


if __name__ == "__main__":
    build(load_data())
