import json
import csv
import io
from typing import Any, List, Dict, Optional

import tkinter as tk
from tkinter import filedialog, messagebox


# -----------------------------
# Tip çıkarma yardımcıları
# -----------------------------

def detect_value_type(v: Any) -> str:
    """
    Tek bir değerin tipini TCF tipi olarak döndür.
    i: int
    f: float
    b: bool
    s: string
    j: json (dict/list veya karışık)
    """
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "b"
    if isinstance(v, int) and not isinstance(v, bool):
        return "i"
    if isinstance(v, float):
        return "f"
    if isinstance(v, (dict, list)):
        return "j"
    # kalan her şey string
    return "s"


def merge_types(t1: str, t2: str) -> str:
    """
    Aynı kolondaki iki tip bilgisini birleştir.
    Öncelik:
    - biri j ise -> j
    - i + f -> f
    - karışık -> j
    - null diğerine uyum sağlar
    """
    if t1 == t2:
        return t1
    if t1 == "null":
        return t2
    if t2 == "null":
        return t1
    if "j" in (t1, t2):
        return "j"
    if (t1, t2) in (("i", "f"), ("f", "i")):
        return "f"
    return "j"


def infer_schema(rows: List[Dict[str, Any]]) -> Dict[str, str]:
    """
    Tüm satırlardan kolon adlarını ve tiplerini çıkar.
    Dönen dict: {col_name: tcf_type}
    """
    schema: Dict[str, str] = {}

    # tüm key'leri topla
    all_keys = set()
    for row in rows:
        if isinstance(row, dict):
            all_keys.update(row.keys())

    for key in all_keys:
        col_type = "null"
        for row in rows:
            if not isinstance(row, dict):
                continue
            v = row.get(key, None)
            t = detect_value_type(v)
            col_type = merge_types(col_type, t)
        if col_type == "null":
            col_type = "s"  # tamamen boşsa string kabul et
        schema[key] = col_type

    return schema


# -----------------------------
# Değerleri stringe çevirme
# -----------------------------

def encode_value(v: Any, tcf_type: str) -> Any:
    """
    Tek bir değeri TCF'e uygun hale getir.
    csv.writer tırnaklama işini kendi yapacak.
    """
    if v is None:
        return ""  # null -> boş hücre

    if tcf_type == "b":
        # bool'ları 1/0 yap
        if isinstance(v, bool):
            return "1" if v else "0"
        s = str(v).strip().lower()
        if s in ("true", "1", "yes"):
            return "1"
        if s in ("false", "0", "no"):
            return "0"
        return ""

    if tcf_type == "i":
        try:
            return str(int(v))
        except Exception:
            return ""

    if tcf_type == "f":
        try:
            return str(float(v))
        except Exception:
            return ""

    if tcf_type == "j":
        try:
            return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            return str(v)

    # string
    return str(v)


# -----------------------------
# Ana fonksiyon: JSON -> TCF
# -----------------------------

def json_to_tcf(data: Any,
                table_name: str = "data",
                columns: Optional[List[str]] = None) -> str:
    """
    data: list[dict] olmalı.
    table_name: @table adı
    columns: kolon sırası; verilmezse key'lerden otomatik çıkarılır.

    Dönüş: TCF metni (str)
    """
    if not isinstance(data, list):
        raise ValueError("json_to_tcf, list[dict] bekliyor.")

    if not data:
        return f"@{table_name}:\n"  # boş tablo

    for i, row in enumerate(data):
        if not isinstance(row, dict):
            raise ValueError(f"Eleman {i} dict değil: {type(row)}")

    # şema çıkar
    schema = infer_schema(data)

    # kolon sırası
    if columns is None:
        columns = sorted(schema.keys())

    # header satırı: @table:col#type,...
    header_cols = [f"{col}#{schema[col]}" for col in columns]
    header_line = f"@{table_name}:" + ",".join(header_cols)

    output = io.StringIO()
    output.write(header_line + "\n")

    writer = csv.writer(output, lineterminator="\n")

    for row in data:
        row_values = []
        for col in columns:
            v = row.get(col, None)
            tcf_type = schema[col]
            encoded = encode_value(v, tcf_type)
            row_values.append(encoded)
        writer.writerow(row_values)

    return output.getvalue()


# -----------------------------
# GUI KISMI (Tkinter)
# -----------------------------

class JsonToTcfApp:
    def __init__(self, master):
        self.master = master
        master.title("JSON → TCF Dönüştürücü")

        self.json_path = None

        # JSON dosyası seçme
        self.btn_select = tk.Button(master, text="JSON Dosyası Seç", command=self.select_file)
        self.btn_select.grid(row=0, column=0, padx=10, pady=10, sticky="w")

        self.lbl_file = tk.Label(master, text="Seçili dosya yok", anchor="w")
        self.lbl_file.grid(row=0, column=1, padx=10, pady=10, sticky="w")

        # Tablo adı
        tk.Label(master, text="Tablo adı (@table):").grid(row=1, column=0, padx=10, pady=5, sticky="e")
        self.entry_table = tk.Entry(master, width=30)
        self.entry_table.insert(0, "data")
        self.entry_table.grid(row=1, column=1, padx=10, pady=5, sticky="w")

        # Liste anahtarı (opsiyonel, örn: nodes)
        tk.Label(master, text="Liste anahtarı (opsiyonel):").grid(row=2, column=0, padx=10, pady=5, sticky="e")
        self.entry_key = tk.Entry(master, width=30)
        self.entry_key.insert(0, "")  # örn: nodes
        self.entry_key.grid(row=2, column=1, padx=10, pady=5, sticky="w")

        # Dönüştür butonu
        self.btn_convert = tk.Button(master, text="Dönüştür ve .tcf kaydet", command=self.convert)
        self.btn_convert.grid(row=3, column=0, columnspan=2, padx=10, pady=15)

    def select_file(self):
        path = filedialog.askopenfilename(
            title="JSON dosyası seç",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )
        if path:
            self.json_path = path
            self.lbl_file.config(text=path)

    def convert(self):
        if not self.json_path:
            messagebox.showerror("Hata", "Önce bir JSON dosyası seçmelisin.")
            return

        table_name = self.entry_table.get().strip() or "data"
        list_key = self.entry_key.get().strip()

        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            messagebox.showerror("Hata", f"JSON okunamadı:\n{e}")
            return

        try:
            # Eğer kullanıcı list_key verdiyse data[list_key] bekliyoruz
            if list_key:
                if not isinstance(data, dict) or list_key not in data:
                    raise ValueError(f"JSON içinde '{list_key}' anahtarı bulunamadı.")
                rows = data[list_key]
            else:
                # doğrudan list[dict] bekliyoruz
                rows = data

            tcf_text = json_to_tcf(rows, table_name=table_name)

        except Exception as e:
            messagebox.showerror("Dönüşüm Hatası", str(e))
            return

        # Çıktı yolunu belirle (.tcf)
        import os
        base, _ = os.path.splitext(self.json_path)
        out_path = base + f"_{table_name}.tcf"

        try:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(tcf_text)
        except Exception as e:
            messagebox.showerror("Hata", f"TCF dosyası yazılamadı:\n{e}")
            return

        messagebox.showinfo("Başarılı", f"TCF oluşturuldu:\n{out_path}")


if __name__ == "__main__":
    root = tk.Tk()
    app = JsonToTcfApp(root)
    root.mainloop()
