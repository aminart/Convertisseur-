"""Tableaux : CSV, Excel (.xlsx) et JSON, dans tous les sens.

- CSV : encodage UTF-8 (avec ou sans BOM) ou Windows-1252, séparateur deviné (; , tabulation ou |).
- Excel → CSV : un fichier par feuille non vide, en UTF-8 avec BOM (Excel l'ouvre sans abîmer les accents).
- JSON : une liste d'objets (une ligne par objet, une colonne par clé) ; les valeurs imbriquées restent en JSON.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
from typing import Any

SEPARATEURS = {"point-virgule": ";", "virgule": ",", "tabulation": "\t"}


def decode_text(content: bytes) -> str:
    """UTF-8 (with or without BOM), else Windows-1252: the encodings of plain text files met on Windows."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def _delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(sample, delimiters=";,\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in ";,\t|"}
        best = max(counts, key=lambda d: counts[d])
        return best if counts[best] else ","


def csv_rows(content: bytes) -> list[list[str]]:
    text = decode_text(content)
    if not text.strip():
        return []
    return [row for row in csv.reader(io.StringIO(text), delimiter=_delimiter(text)) if any(c.strip() for c in row)]


def _nombre(value: str) -> Any:
    """« 12 », « 3,5 » ou « 3.5 » deviennent des nombres dans Excel ; le reste reste du texte (codes à zéro initial compris)."""
    v = value.strip()
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})", v):
        return int(v)
    if re.fullmatch(r"-?(0|[1-9]\d{0,14})[.,]\d+", v):
        return float(v.replace(",", "."))
    return value


def _excel_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return json.dumps(value, ensure_ascii=False)


def _feuille(workbook, title: str, rows: list[list[Any]]) -> None:
    from openpyxl.styles import Font

    sheet = workbook.create_sheet(_sheet_title(title, workbook.sheetnames))
    for row in rows:
        sheet.append([_excel_value(v) for v in row])
    if rows:
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        sheet.freeze_panes = "A2"
        for column in sheet.columns:
            width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
            sheet.column_dimensions[column[0].column_letter].width = min(60, max(8, width + 2))


def _sheet_title(title: str, used: list[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", title).strip()[:31] or "Feuille"
    name, n = base, 1
    while name in used:
        n += 1
        name = f"{base[:28]} {n}"
    return name


def _workbook_bytes(sheets: list[tuple[str, list[list[Any]]]]) -> bytes:
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets:
        _feuille(workbook, title, rows)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def csv_to_xlsx(content: bytes, title: str) -> bytes:
    rows = csv_rows(content)
    if not rows:
        raise ValueError("Ce fichier CSV est vide.")
    return _workbook_bytes([(title, [rows[0]] + [[_nombre(v) for v in r] for r in rows[1:]])])


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, dt.datetime):
        return value.strftime("%d/%m/%Y %H:%M") if (value.hour, value.minute) != (0, 0) else value.strftime("%d/%m/%Y")
    if isinstance(value, dt.date):
        return value.strftime("%d/%m/%Y")
    return str(value)


def xlsx_sheets(content: bytes) -> list[tuple[str, list[list[Any]]]]:
    """(titre, lignes non vides) de chaque feuille non vide, colonnes vides en fin de ligne retirées."""
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheets = []
        for sheet in workbook.worksheets:
            rows = [list(r) for r in sheet.iter_rows(values_only=True) if any(v not in (None, "") for v in r)]
            if not rows:
                continue
            width = max(max((i + 1 for i, v in enumerate(r) if v not in (None, "")), default=0) for r in rows)
            sheets.append((sheet.title, [r[:width] + [None] * (width - len(r[:width])) for r in rows]))
        return sheets
    finally:
        workbook.close()


def _csv_bytes(rows: list[list[Any]], separator: str) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=separator, lineterminator="\r\n")
    for row in rows:
        writer.writerow([_cell_text(v) for v in row])
    return buffer.getvalue().encode("utf-8-sig")


def xlsx_to_csv(content: bytes, title: str, separator: str = ";") -> list[tuple[str, bytes]]:
    sheets = xlsx_sheets(content)
    if not sheets:
        raise ValueError("Ce classeur Excel ne contient aucune donnée.")
    if len(sheets) == 1:
        return [(f"{title}.csv", _csv_bytes(sheets[0][1], separator))]
    return [(f"{title} - {_safe(name)}.csv", _csv_bytes(rows, separator)) for name, rows in sheets]


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', " ", name).strip() or "Feuille"


def _records(rows: list[list[Any]]) -> list[dict[str, Any]]:
    header = [_cell_text(h).strip() or f"Colonne {i}" for i, h in enumerate(rows[0], start=1)]
    seen: dict[str, int] = {}
    keys = []
    for h in header:  # deux colonnes du même nom : « Nom », « Nom 2 »
        seen[h] = seen.get(h, 0) + 1
        keys.append(h if seen[h] == 1 else f"{h} {seen[h]}")
    out = []
    for row in rows[1:]:
        record = {}
        for key, value in zip(keys, list(row) + [None] * (len(keys) - len(row))):
            if isinstance(value, (dt.date, dt.datetime)):
                value = value.isoformat()
            elif isinstance(value, float) and value.is_integer():
                value = int(value)
            record[key] = "" if value is None else value
        out.append(record)
    return out


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def csv_to_json(content: bytes) -> bytes:
    rows = csv_rows(content)
    if not rows:
        raise ValueError("Ce fichier CSV est vide.")
    return _json_bytes([{k: _nombre(v) if isinstance(v, str) else v for k, v in r.items()} for r in _records(rows)])


def xlsx_to_json(content: bytes) -> bytes:
    sheets = xlsx_sheets(content)
    if not sheets:
        raise ValueError("Ce classeur Excel ne contient aucune donnée.")
    if len(sheets) == 1:
        return _json_bytes(_records(sheets[0][1]))
    return _json_bytes({name: _records(rows) for name, rows in sheets})


def json_tables(content: bytes) -> list[tuple[str, list[list[Any]]]]:
    """Un JSON lu comme des tableaux : une liste d'objets, ou un objet dont les valeurs sont des listes d'objets."""
    try:
        data = json.loads(decode_text(content))
    except json.JSONDecodeError as exc:
        erreur = ValueError(f"Ce fichier JSON contient une erreur de syntaxe, ligne {exc.lineno}.")
        erreur.technique = f"{exc.msg} (ligne {exc.lineno}, colonne {exc.colno})"  # type: ignore[attr-defined]
        raise erreur from exc

    def table(items: list[Any]) -> list[list[Any]] | None:
        if not items or not all(isinstance(i, dict) for i in items):
            return None
        keys: list[str] = []
        for item in items:
            keys += [k for k in item if k not in keys]
        return [keys] + [[item.get(k) for k in keys] for item in items]

    if isinstance(data, list):
        t = table(data)
        if t is None and data and all(not isinstance(i, (dict, list)) for i in data):
            t = [["Valeur"]] + [[i] for i in data]
        if t:
            return [("Données", t)]
    elif isinstance(data, dict):
        tables = [(str(k), t) for k, v in data.items() if isinstance(v, list) and (t := table(v))]
        if tables:
            return tables
        return [("Données", [["Clé", "Valeur"]] + [[k, v] for k, v in data.items()])]
    raise ValueError("Ce JSON ne contient pas de tableau : il faut une liste d'objets, par exemple [{\"nom\": \"…\"}, …].")


def json_to_xlsx(content: bytes) -> bytes:
    return _workbook_bytes(json_tables(content))


def json_to_csv(content: bytes, title: str, separator: str = ";") -> list[tuple[str, bytes]]:
    tables = json_tables(content)
    if len(tables) == 1:
        return [(f"{title}.csv", _csv_bytes(tables[0][1], separator))]
    return [(f"{title} - {_safe(name)}.csv", _csv_bytes(rows, separator)) for name, rows in tables]


def csv_to_csv(content: bytes, title: str, separator: str = ";") -> list[tuple[str, bytes]]:
    """Change le séparateur et l'encodage d'un CSV (UTF-8 avec BOM)."""
    rows = csv_rows(content)
    if not rows:
        raise ValueError("Ce fichier CSV est vide.")
    return [(f"{title}.csv", _csv_bytes(rows, separator))]
