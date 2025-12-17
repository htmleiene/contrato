# =========================
# SETUP
# =========================
import re
import csv
import logging
from pathlib import Path
from typing import Dict
import pdfplumber
import pytesseract
from pdf2image import convert_from_path
from unidecode import unidecode

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

# =========================
# CONSTANTES CERTDOX
# =========================
COLS = [
    "ALUNO (nome)",
    "NOME SOCIAL DO ALUNO",
    "IDENTIDADE (RG)",
    "DATA NASCIMENTO",
    "E-MAIL",
    "LOGRADOURO",
    "CEP",
    "BAIRRO",
    "CIDADE",
    "IES",
    "CÓD PERÍODO LETIVO/IES",
    "CAMPUS",
    "CURSO",
    "TURNO",
    "PERÍODO DE ENTRADA",
    "PERÍODO EM CURSO",
]

# =========================
# HELPERS
# =========================
def normalize_text(text: str) -> str:
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()

def normalize_rg(rg: str) -> str:
    return re.sub(r"[^0-9Xx]", "", rg or "").upper()

def normalize_cep(cep: str) -> str:
    digits = re.sub(r"\D", "", cep or "")
    return f"{digits[:5]}-{digits[5:]}" if len(digits) == 8 else ""

def split_street(street: str) -> str:
    if not street:
        return ""
    m = re.search(r"(.+?)(?:[, ]+\d{1,6})", street)
    return m.group(1).strip() if m else street.strip()

def capture_between(text: str, start: str, stops: list[str]) -> str:
    pattern = rf"{start}\s*(.+?)\s*(?={'|'.join(stops)})"
    m = re.search(pattern, text, flags=re.I | re.S)
    return m.group(1).strip() if m else ""

# =========================
# OCR + PDF
# =========================
def ocr_pdf(path: Path) -> str:
    images = convert_from_path(str(path), dpi=300)
    texts = []
    for img in images:
        texts.append(
            pytesseract.image_to_string(
                img,
                lang="por",
                config="--oem 1 --psm 6"
            )
        )
    return "\n".join(texts)

def read_pdf(path: Path) -> str:
    text = ""
    with pdfplumber.open(str(path)) as pdf:
        first_page = pdf.pages[0]
        t = first_page.extract_text() or ""
        text += t
    if len(re.findall(r"\w", text)) < 100:
        logging.info("Usando OCR (PDF escaneado)")
        text = ocr_pdf(path)
    return normalize_text(text)

# =========================
# EXTRAÇÃO (MODELO DO SEU CONTRATO)
# =========================
def extract_contract_fields(text: str) -> Dict[str, str]:
    out = {
        "ALUNO (nome)": "",
        "NOME SOCIAL DO ALUNO": "",
        "IDENTIDADE (RG)": "",
        "DATA NASCIMENTO": "",
        "LOGRADOURO": "",
        "CEP": "",
        "BAIRRO": "",
        "CIDADE": "",
    }

    # ALUNO
    aluno = capture_between(
        text,
        r"ALUNO BENEFICIADO:",
        [r"NOME SOCIAL", r"FILIA", r"CPF:", r"C\.?\s*I\.?", r"ENDERE"]
    )
    if not aluno:
        aluno = capture_between(
            text,
            r"CONTRATANTE:",
            [r"ENDERE", r"CPF:", r"C\.?\s*I\.?", r"ALUNO"]
        )
    out["ALUNO (nome)"] = aluno
    out["NOME SOCIAL DO ALUNO"] = aluno

    # RG
    m_rg = re.search(r"C\.?\s*I\.?\s*:\s*([0-9Xx.\-\/ ]+)", text)
    if m_rg:
        out["IDENTIDADE (RG)"] = normalize_rg(m_rg.group(1))

    # DATA NASCIMENTO (DN)
    m_dn = re.search(r"\bDN\b\s*[:\-]?\s*(\d{2}/\d{2}/\d{4})", text)
    if m_dn:
        out["DATA NASCIMENTO"] = m_dn.group(1)

    # ENDEREÇO
    endereco = capture_between(
        text,
        r"ENDERE[ÇC]O:",
        [r"\bB:", r"\bCEP:", r"CPF:", r"C\.?\s*I\.?", r"ALUNO"]
    )
    out["LOGRADOURO"] = split_street(endereco)

    # BAIRRO
    bairro = capture_between(
        text,
        r"\bB:",
        [r"\bCEP:", r"CPF:", r"C\.?\s*I\.?", r"ALUNO"]
    )
    out["BAIRRO"] = bairro

    # CEP
    cep = capture_between(
        text,
        r"\bCEP:",
        [r"CPF:", r"C\.?\s*I\.?", r"ALUNO"]
    )
    out["CEP"] = normalize_cep(cep)

    # CIDADE (NATURALIDADE)
    cidade = capture_between(
        text,
        r"NATURALIDADE:",
        [r"CPF:", r"C\.?\s*I\.?", r"CURSO:", r"TURNO:"]
    )
    out["CIDADE"] = cidade

    return out

# =========================
# PIPELINE
# =========================
def process_contract(path: Path) -> Dict[str, str]:
    text = read_pdf(path)
    fields = extract_contract_fields(text)
    record = {c: "" for c in COLS}
    record.update(fields)
    # Sem campos fixos
    return record

# =========================
# MAIN (ARQUIVO FIXO)
# =========================
def main():
    contrato = Path("/content/contrato.pdf")
    if not contrato.exists():
        raise FileNotFoundError("Suba um arquivo chamado contrato.pdf")
    row = process_contract(contrato)
    with open("saida_certdox.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLS)
        writer.writeheader()
        writer.writerow(row)
    print("✅ CSV gerado com sucesso: saida_certdox.csv")

# =========================
if _name_ == "_main_":
    main()
