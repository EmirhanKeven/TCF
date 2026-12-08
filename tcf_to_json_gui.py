import json
import csv
from typing import Any, Dict, List, Tuple

import tkinter as tk
from tkinter import filedialog, messagebox


# -----------------------------
# TCF PARSE YARDIMCILARI
# -----------------------------

def parse_tcf_header(header_line: str) -> Tuple[str, Dict[str, str]]:
    """
    Header satırını parse et:
    '@table:col1#i,col2#s,col3#b' gibi.

    Döner:
      table_name, {col_name: tcf_type}
    """
    header_line = header_line.strip()
    if not header_line.startswith("@"):
        raise ValueError("TCF header satırı '@' ile başlamalı.")

    try:
        table_part, cols_part = header_line[1:].split(":", 1)
    except ValueError:
        raise ValueError("TCF header formatı '@table:col#type,...' olmalı.")

    table_name = table_part.strip()
    if not table_name:
        table_name = "data"

    schema: Dict[str, str] = {}
    cols_part = cols_part.strip()
    if not cols_part:
        raise ValueError("TCF header içinde kolon tanımı yok.")

    col_defs = cols_part.split(",")
    for c in col_defs:
        c = c.strip()
        if not c:
            continue
        if "#" not in c:
            raise ValueError(f"Kolon tanımı geçersiz: '{c}' (col#type bekleniyor)")
        col_name, col_type = c.split("#", 1)
        col_name = col_name.strip()
        col_type = col_type.strip()
        if col_type not in ("i", "f", "b", "s", "j"):
            raise ValueError(f"Desteklenmeyen TCF tipi: '{col_type}'")
        schema[col_name] = col_type

    if not schema:
        raise ValueError("TCF header'da hiçbir kolon bulunamadı.")

    return table_name, schema


def decode_value(raw: str, tcf_type: str) -> Any:
    """
    Tek bir hücre değerini TCF tipine göre JSON değerine çevir.
    """
    if raw == "":
        return None  # boş hücre -> null

    if tcf_type == "b":
        s = str(raw).strip()
        if s in ("1", "true", "True", "yes", "YES"):
            return True
        if s in ("0", "false", "False", "no", "NO"):
            return False
        # tanımsızsa None da yapılabilir, ama burada True yapsak bile riskli
        return True

    if tcf_type == "i":
        try:
            return int(raw)
        except Exception:
            # bozuksa string olarak bırakmak yerine None yapmak da bir seçenek
            return None

    if tcf_type == "f":
        try:
            return float(raw)
        except Exception:
            return None

    if tcf_type == "j":
        # nested json olarak parse etmeye çalış
        s = str(raw)
        try:
            return json.loads(s)
        except Exception:
            # parse edilemezse string olarak dön
            return s

    # string tipi
    return str(raw)


def tcf_to_json_list(tcf_text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """
    TCF metnini al, tablo adını ve JSON list[dict] çıktısını döndür.

    Girdi:
      @table:col1#i,col2#s
      1,"foo"
      2,"bar"

    Çıktı:
      ("table", [{"col1": 1, "col2": "foo"}, ...])
    """
    lines = tcf_text.splitlines()
    if not lines:
        raise ValueError("TCF boş.")

    header_line = lines[0]
    table_name, schema = parse_tcf_header(header_line)

    # Kalan satırları CSV gibi parse edelim
    data_lines = lines[1:]
    reader = csv.reader(data_lines)

    col_names = list(schema.keys())
    result: List[Dict[str, Any]] = []

    for row in reader:
        if not row:
            # boş satır
            continue
        # Eğer kolon sayısından fazla/az ise, ihtiyaca göre kırpabiliriz.
        # Burada fazlaları yok sayıyoruz, eksikleri None yapıyoruz.
        row_values = list(row)
        if len(row_values) < len(col_names):
            row_values += [""] * (len(col_names) - len(row_values))
        elif len(row_values) > len(col_names):
            row_values = row_values[:len(col_names)]

        obj: Dict[str, Any] = {}
        for col_name, raw_value in zip(col_names, row_values):
            tcf_type = schema[col_name]
            value = decode_value(raw_value, tcf_type)
            obj[col_name] = value

        result.append(obj)

    return table_name, result


# -----------------------------
# GUI KISMI (Tkinter)
# -----------------------------

class TcfToJsonApp:
    def __init__(self, master):
        self.master = master
        master.title("TCF → JSON Dönüştürücü")

        self.tcf_path = None

        # TCF dosyası seçme
        self.btn_select = tk.Button(master, text="TCF Dosyası Seç", command=self.select_file)
        self.btn_select.grid(row=0, column=0, padx=10, pady=10, sticky="w")

        self.lbl_file = tk.Label(master, text="Seçili dosya yok", anchor="w")
        self.lbl_file.grid(row=0, column=1, padx=10, pady=10, sticky="w")

        # JSON root sarmalayıcı anahtar (opsiyonel)
        # Örn: 'nodes' dersen -> {"nodes": [ ... ]}
        tk.Label(master, text="Listeyi şu anahtarla sar (opsiyonel):").grid(
            row=1, column=0, padx=10, pady=5, sticky="e"
        )
        self.entry_wrap_key = tk.Entry(master, width=30)
        self.entry_wrap_key.insert(0, "")  # örn: nodes
        self.entry_wrap_key.grid(row=1, column=1, padx=10, pady=5, sticky="w")

        # Dönüştür butonu
        self.btn_convert = tk.Button(master, text="Dönüştür ve .json kaydet", command=self.convert)
        self.btn_convert.grid(row=2, column=0, columnspan=2, padx=10, pady=15)

    def select_file(self):
        path = filedialog.askopenfilename(
            title="TCF dosyası seç",
            filetypes=[("TCF Files", "*.tcf"), ("All Files", "*.*")]
        )
        if path:
            self.tcf_path = path
            self.lbl_file.config(text=path)

    def convert(self):
        if not self.tcf_path:
            messagebox.showerror("Hata", "Önce bir TCF dosyası seçmelisin.")
            return

        wrap_key = self.entry_wrap_key.get().strip()

        try:
            with open(self.tcf_path, "r", encoding="utf-8") as f:
                tcf_text = f.read()
        except Exception as e:
            messagebox.showerror("Hata", f"TCF dosyası okunamadı:\n{e}")
            return

        try:
            table_name, rows = tcf_to_json_list(tcf_text)
        except Exception as e:
            messagebox.showerror("Dönüşüm Hatası", str(e))
            return

        # JSON çıktısını oluştur
        if wrap_key:
            data = {wrap_key: rows}
        else:
            data = rows

        # Çıktı yolu (.json)
        import os
        base, _ = os.path.splitext(self.tcf_path)
        out_path = base + f"_{table_name}.json"

        try:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            messagebox.showerror("Hata", f"JSON dosyası yazılamadı:\n{e}")
            return

        messagebox.showinfo("Başarılı", f"JSON oluşturuldu:\n{out_path}")


if __name__ == "__main__":
    root = tk.Tk()
    app = TcfToJsonApp(root)
    root.mainloop()
