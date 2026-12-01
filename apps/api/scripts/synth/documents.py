"""Render synthetic invoice and evidence attachments and their offline text."""

import re
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from gtts import gTTS
from gtts.tts import gTTSError
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, features
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

CHARGE_LABELS = {
    "freight": "Freight",
    "detention": "Detention",
    "extra_drop": "Extra Drop",
    "loading": "Loading",
    "toll": "Toll",
}
BLUE = "#183b51"
PALE = "#edf3f4"
FONT_BASE = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosansdevanagari/"
HINDI_FONT = "NotoSansDevanagari.ttf"


def voice_audio(cache_dir, script):
    cached = cache_dir / f"{sha256(script.encode('utf-8')).hexdigest()}.mp3"
    if cached.is_file():
        data = cached.read_bytes()
        if not data:
            raise RuntimeError(f"Cached Hindi voice audio is empty: {cached}")
        return data
    audio = BytesIO()
    try:
        gTTS(script, lang="hi", timeout=30).write_to_fp(audio)
    except gTTSError as exc:
        raise RuntimeError(f"Could not download Hindi voice audio for {cached.name}") from exc
    data = audio.getvalue()
    if not data:
        raise RuntimeError(f"gTTS returned no audio for {cached.name}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=cache_dir, delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        temporary_path.replace(cached)
    finally:
        temporary_path.unlink(missing_ok=True)
    return data


def prepare_font(out):
    fonts = out / "_fonts"
    version = fonts / HINDI_FONT
    license_file = fonts / "OFL.txt"
    if not version.is_file() or not license_file.is_file():
        try:
            with urlopen(FONT_BASE + "NotoSansDevanagari%5Bwdth%2Cwght%5D.ttf", timeout=15) as response:
                font_data = response.read()
            with urlopen(FONT_BASE + "OFL.txt", timeout=15) as response:
                license_data = response.read()
            fonts.mkdir(parents=True, exist_ok=True)
            version.write_bytes(font_data)
            license_file.write_bytes(license_data)
        except OSError as exc:
            print(f"Noto Sans Devanagari unavailable, using English-only photos: {exc}")
            return None
    if not features.check_feature("raqm"):
        print("Pillow RAQM is unavailable, using English-only photo text.")
        return None
    return version


def amount_label(value):
    return f"{Decimal(value):,.2f}"


def totals(lines, q):
    subtotal = sum((line.billed_amount for line in lines), Decimal("0.00"))
    gst = q(subtotal * Decimal("0.05"))
    return subtotal, gst, subtotal + gst


def refs(line):
    parts = []
    if line.lr_no:
        parts.append(f"LR No: {line.lr_no}")
    if line.truck_no:
        parts.append(f"Truck: {line.truck_no}")
    if line.route:
        if " -> " in line.route:
            origin, destination = line.route.split(" -> ")
            parts.extend((f"From: {origin}", f"To: {destination}"))
        else:
            parts.append(f"Lane: {line.route}")
    if line.vehicle:
        parts.append(f"Vehicle Type: {line.vehicle}")
    return parts


def invoice_pdf(path, case, totals):
    page = canvas.Canvas(str(path), pagesize=A4, invariant=True)
    page.setTitle(f"Freight invoice {case.bill_no}")
    page.setAuthor(case.transporter["name"])
    width, height = A4
    page.setFillColor(HexColor(BLUE))
    page.rect(0, height - 124, width, 124, fill=1, stroke=0)
    page.setFillColor(HexColor("#ffffff"))
    page.setFont("Helvetica-Bold", 23)
    page.drawString(42, height - 55, case.transporter["name"])
    page.setFont("Helvetica", 11)
    page.drawString(42, height - 80, f"GSTIN {case.transporter['gstin']}  |  Dispatch desk {case.transporter['phone']}")
    page.drawString(42, height - 101, "ROAD TRANSPORT AND LOGISTICS")
    page.setFillColor(HexColor(BLUE))
    page.setFont("Helvetica-Bold", 17)
    page.drawString(42, height - 163, "Freight invoice")
    page.setFont("Helvetica", 11)
    page.drawString(42, height - 189, f"Bill No: {case.bill_no}")
    page.drawRightString(width - 42, height - 189, f"Bill Date: {case.date}")
    page.drawString(42, height - 211, "Bill to: Kaveri Components Pvt. Ltd.")
    y = height - 258
    page.setFillColor(HexColor(PALE))
    page.rect(42, y - 10, width - 84, 28, fill=1, stroke=0)
    page.setFillColor(HexColor(BLUE))
    page.setFont("Helvetica-Bold", 11)
    page.drawString(54, y, "Charge / shipment reference")
    page.drawRightString(width - 54, y, "Amount (INR)")
    for line in case.lines:
        y -= 34
        page.setFont("Helvetica-Bold", 11)
        page.drawString(54, y, CHARGE_LABELS[line.charge])
        page.drawRightString(width - 54, y, amount_label(line.billed_amount))
        parts = refs(line)
        for i in range(0, len(parts), 3):
            y -= 17
            page.setFont("Helvetica", 9)
            page.drawString(54, y, "   |   ".join(parts[i:i + 3]))
        y -= 12
        page.setStrokeColor(HexColor("#c8d5d8"))
        page.line(42, y, width - 42, y)
    for name, value in zip(("Subtotal", "GST (5%)", "Total invoice value"), totals, strict=True):
        y -= 24
        page.setFont("Helvetica-Bold" if name.startswith("Total") else "Helvetica", 11)
        page.drawString(width - 220, y, name)
        page.drawRightString(width - 54, y, amount_label(value))
    page.setFont("Helvetica-Oblique", 9)
    page.drawString(42, 47, "Computer-generated invoice. Please quote the bill number in correspondence.")
    page.save()


def invoice_xlsx(path, case, totals):
    book = Workbook()
    book.properties.creator = case.transporter["name"]
    book.properties.created = book.properties.modified = datetime.fromisoformat(case.date)
    sheet = book.active
    sheet.title = "Freight invoice"
    sheet.append([case.transporter["name"]])
    sheet.append(["Bill No", case.bill_no])
    sheet.append(["Bill Date", case.date])
    sheet.append(["GSTIN", case.transporter["gstin"]])
    sheet.append([])
    sheet.append(["Charge Type", "Description", "LR No", "Truck No", "Origin", "Destination",
                  "Vehicle Type", "Amount INR"])
    for line in case.lines:
        origin, _, destination = (line.route or "").partition(" -> ")
        sheet.append([CHARGE_LABELS[line.charge], line.route, line.lr_no, line.truck_no,
                      origin if destination else None, destination or None,
                      line.vehicle, line.billed_amount])
    for label, value in zip(("Subtotal", "GST (5%)", "Total invoice value"), totals, strict=True):
        sheet.append([label, None, None, None, None, None, None, value])
    for cell in sheet[6]:
        cell.fill = PatternFill("solid", fgColor=BLUE[1:])
        cell.font = Font(bold=True, color="FFFFFF")
    for row in sheet.iter_rows(min_row=7, min_col=8, max_col=8):
        row[0].number_format = "#,##0.00"
    sheet["A1"].font = Font(size=16, bold=True, color=BLUE[1:])
    for i, width in enumerate((21, 28, 14, 18, 17, 17, 15, 15), 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet["B2"].alignment = Alignment(horizontal="left")
    sheet.freeze_panes = "A7"
    buffer = BytesIO()
    book.save(buffer)
    # Openpyxl writes the current time into the document metadata and the ZIP entries.
    with ZipFile(buffer) as generated, ZipFile(path, "w", compression=ZIP_DEFLATED) as stable:
        for name in generated.namelist():
            data = generated.read(name)
            if name == "docProps/core.xml":
                data = re.sub(rb'(?<=W3CDTF">)[^<]+(?=</dcterms:modified>)',
                              f"{case.date}T00:00:00Z".encode(), data)
            stable.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)


def invoice_text(case, totals, *, noisy):
    parts = [case.transporter["name"], f"GSTIN: {case.transporter['gstin']}",
             f"Bill {'N0' if noisy else 'No'}: {case.bill_no}", f"Bill Date: {case.date}",
             "Charge | Reference | Amount (INR)"]
    for line in case.lines:
        reference = refs(line)
        parts.append(" | ".join([CHARGE_LABELS[line.charge], *reference,
                                 f"INR {amount_label(line.billed_amount)}"]))
    parts.extend(f"{label}: INR {amount_label(value)}"
                 for label, value in zip(("Subtotal", "GST (5%)", "Total"), totals, strict=True))
    return "\n".join(parts) + "\n"


def photo_fields(case, kind):
    shipment = case.shipment
    times = {key: datetime.fromisoformat(shipment[key]).strftime("%d/%m/%Y %H:%M")
             for key in ("dispatched_at", "gate_in_at", "unloaded_at")}
    truck = shipment["truck_no"]
    spaced_truck = f"{truck[:2]} {truck[2:4]}-{truck[4:-4]} {truck[-4:]}"
    fields = [("LR No", shipment["lr_no"]), ("Truck", spaced_truck)]
    if kind == "lr_photo":
        fields.extend((
            ("Lane", f"{case.lines[0].route} {shipment['vehicle_type']}"),
            ("Vehicle Type", shipment["vehicle_type"]),
            ("Dispatch Date", times["dispatched_at"]), ("Weight kg", shipment["weight_kg"]),
        ))
    else:
        fields.extend((
            ("Gate In", times["gate_in_at"]), ("Unloaded", times["unloaded_at"]),
            ("Drops", str(shipment["drops"])), ("Received By", "Stores / inward desk"),
        ))
    return fields


def photo(path, case, kind, fields, rng, hindi_font):
    title = "LORRY RECEIPT" if kind == "lr_photo" else "PROOF OF DELIVERY"
    width, height = 940, 700
    paper = Image.new("RGB", (width, height), "#faf4df")
    draw = ImageDraw.Draw(paper)
    regular = ImageFont.load_default(size=25)
    heading = ImageFont.load_default(size=34)
    script = Path("C:/Windows/Fonts/segoesc.ttf")
    handwriting = ImageFont.truetype(str(script), 28) if script.is_file() else ImageFont.load_default(size=28)
    draw.rectangle((25, 25, width - 25, height - 25), outline=BLUE, width=3)
    draw.text((53, 48), case.transporter["name"].upper(), font=regular, fill=BLUE)
    draw.text((53, 88), title, font=heading, fill=BLUE)
    if hindi_font and case.lang != "en":
        translated = "माल रसीद" if kind == "lr_photo" else "माल प्राप्ति प्रमाण"
        draw.text((width - 56, 93), translated, font=ImageFont.truetype(str(hindi_font), 29),
                  fill=BLUE, anchor="ra", language="hi")
    for i, (label, value) in enumerate(fields):
        y = 151 + i * 65
        draw.line((53, y + 50, width - 53, y + 50), fill="#b7b5a8", width=2)
        draw.text((57, y + 9), label, font=regular, fill=BLUE)
        draw.text((287, y + rng.randint(0, 11)), value, font=handwriting, fill="#223965")
    stamp = "DISPATCHED" if kind == "lr_photo" else "RECEIVED"
    draw.rounded_rectangle((width - 266, height - 125, width - 58, height - 58), 8,
                           outline="#9d413c", width=4)
    draw.text((width - 162, height - 91), stamp, font=regular, anchor="mm", fill="#9d413c")
    draw.text((57, height - 87), "Checked: R. Patil", font=handwriting, fill="#223965")
    messy = case.scenario == "messy_ref"
    if messy:
        crease = rng.randint(422, 453)
        draw.line((crease, 0, crease + 90, height), fill="#d5c8af", width=3)
        draw.line((crease + 3, 0, crease + 93, height), fill="#fff8ea", width=2)
        edge_shadow = Image.linear_gradient("L").transform(
            paper.size, Image.Transform.AFFINE, (0, 0, 0, 0.16, 0.105, 20), Image.Resampling.BILINEAR,
        )
        shadow = ImageOps.colorize(edge_shadow, "#595044", "white", blackpoint=42, whitepoint=190)
        paper = ImageChops.multiply(paper, shadow)
    light = Image.linear_gradient("L").resize(paper.size).rotate(180)
    shadow = ImageOps.colorize(light, "#b39c7f", "#fffdf3")
    paper = Image.blend(paper, ImageChops.multiply(paper, shadow), 0.48)
    paper = ImageOps.expand(paper, border=65, fill="#57564e")
    paper = paper.transform(paper.size, Image.Transform.PERSPECTIVE,
                            (1, 0.025, -9, 0.02, 1, -12, 0.00004, 0.000025),
                            Image.Resampling.BICUBIC, fillcolor="#57564e")
    paper = paper.rotate(rng.choice((-3.4, -2.6, 2.8, 3.2)), resample=Image.Resampling.BICUBIC,
                         expand=True, fillcolor="#57564e")
    paper = paper.filter(ImageFilter.GaussianBlur(2.55 if messy else 0.75))
    grain = Image.frombytes("L", paper.size, rng.randbytes(paper.width * paper.height)).convert("RGB")
    quality = rng.randint(18, 25) if messy else rng.randint(43, 59)
    Image.blend(paper, grain, 0.075 if messy else 0.055).save(path, quality=quality, optimize=True)


def photo_text(fields, kind, case, *, hindi):
    title = "L0RRY RECEIPT" if kind == "lr_photo" else "PROOF 0F DELIVERY"
    parts = [case.transporter["name"], title]
    if hindi:
        parts.append("माल रसीद" if kind == "lr_photo" else "माल प्राप्ति प्रमाण")
    for label, value in fields:
        if case.rate_only and label in {"LR No", "Truck"}:
            value = "[illegible]"
        label = {"LR No": "LR N0", "Weight kg": "Weightkg", "Received By": "Receivcd By"}.get(label, label)
        if label == "Truck":
            value = value.replace(" ", "", 1)
        parts.append(f"{label}: {value}")
    return "\n".join(parts) + "\n"
