"""Tk viewer. Opening a file is read-only until the user chooses to save it."""

import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from . import harmony, store
from .fusion_demo import example
from .harmony_view import Worksheet
from .intake import InvalidExport, read_export
from .report import compare, preview


class Viewer:
    def __init__(self, root, demo, db):
        self.db = db
        self.data = None
        self.record = None
        self.ballots = {}
        self.status = tk.StringVar(root, value="미리보기는 저장되지 않습니다. 외부 전송 없이 이 PC에서 처리합니다.")
        root.title("dig_drink_lab  ·  시음 기록 비교")
        root.geometry("970x740")
        root.minsize(765, 655)
        pane = ttk.Frame(root, padding=16)
        pane.pack(fill="both", expand=True)
        ttk.Label(pane, text="시음 기록과 향미 조화", font=("맑은 고딕", 16, "bold")).pack(anchor="w")
        top = ttk.Frame(pane)
        top.pack(fill="x", pady=10)
        ttk.Button(top, text="JSON·CSV 열기", command=self.choose).pack(side="left")
        ttk.Button(top, text="가상 예시", command=lambda: self.open_file(demo)).pack(side="left", padx=6)
        self.history = ttk.Combobox(top, state="readonly", width=31)
        self.history.pack(side="left", padx=6)
        self.history.bind("<<ComboboxSelected>>", self.reopen)
        self.save_button = ttk.Button(top, text="이 PC에 저장", command=self.save, state="disabled")
        self.save_button.pack(side="right")
        ttk.Label(pane, textvariable=self.status, wraplength=670).pack(anchor="w", pady=(0, 8))
        self.tabs = ttk.Notebook(pane)
        self.tabs.pack(fill="both", expand=True)
        summary = ttk.Frame(self.tabs, padding=10)
        self.sheet = Worksheet(self.tabs, self)
        self.tabs.add(summary, text="  시료 비교  ")
        self.tabs.add(self.sheet, text="  향·맛 조화 분석  ")
        bar = ttk.Frame(summary)
        bar.pack(fill="x", pady=(0, 8))
        self.selectors = []
        for label in ("기준 시료", "비교 시료"):
            ttk.Label(bar, text=label).pack(side="left")
            selector = ttk.Combobox(bar, state="readonly", width=8)
            selector.pack(side="left", padx=(6, 14))
            selector.bind("<<ComboboxSelected>>", self.render)
            self.selectors.append(selector)
        self.text = ScrolledText(summary, wrap="word", padx=12, pady=10, relief="flat",
                                 font=("맑은 고딕", 10), spacing3=4)
        self.text.pack(fill="both", expand=True)
        self.display("dig_drink에서 내보낸 파일을 열거나 가상 예시로 시작하세요.\n"
                     "‘향·맛 조화 분석’에서 조화 실험 예시와 배치별 평가를 볼 수 있습니다.\n"
                     "제품 정보만 있는 시료는 따로 표시합니다.\n"
                     "저장한 자료는 위 목록에서 다시 열 수 있습니다.")
        self.refresh()

    def display(self, text):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", text)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def refresh(self):
        try:
            self.items = store.history(self.db)
        except (OSError, sqlite3.Error):
            self.items = []
            self.status.set("저장 목록을 읽을 수 없습니다. 파일 미리보기는 가능합니다.")
        self.history.configure(values=[f"#{n} · {d} UTC · {count}건" for n, d, _, count in self.items])
        self.history.set("저장 기록 다시 열기" if self.items else "저장한 기록 없음")

    def choose(self):
        path = filedialog.askopenfilename(title="dig_drink 내보내기 파일 선택",
                                          filetypes=[("dig_drink", "*.json *.csv")])
        if path:
            self.open_file(Path(path))

    def open_file(self, path):
        self.history.set("파일 미리보기")
        self.load(lambda: (read_export(path), {}), "미리보기")

    def fusion_demo(self):
        self.history.set("조화 실험 예시")
        self.load(example, "가상 17배치 · 감귤 향과 쓴맛의 관계를 임의로 설정한 예시")
        self.tabs.select(self.sheet)

    def reopen(self, event=None):
        index = self.history.current()
        if index >= 0:
            number = self.items[index][0]
            self.load(lambda: (store.load(number, self.db), store.ratings(number, self.db)),
                      f"저장 기록 #{number}", record=number)

    def load(self, reader, label, *, record=None):
        self.data = None
        self.record = None
        self.ballots = {}
        self.sheet.reset([])
        self.save_button.configure(state="disabled")
        for selector in self.selectors:
            selector.set("")
            selector.configure(values=())
        self.display("")
        try:
            data, ballots = reader()
        except InvalidExport as exc:
            self.status.set(f"자료 확인 필요 · {exc}")
            return
        except (OSError, sqlite3.Error):
            self.status.set("로컬 자료를 열 수 없습니다.")
            return
        self.data = data
        self.record, self.ballots = record, ballots
        if record is None and not (data.demo or data.draft):
            self.save_button.configure(state="normal")
        self.status.set(label + (" · 시연·초안은 저장할 수 없습니다." if data.demo or data.draft else ""))
        choices = [s.sample for s in data.samples if s.observations]
        self.sheet.reset(choices)
        for i, selector in enumerate(self.selectors):
            selector.configure(values=choices)
            if len(choices) == 2:
                selector.current(i)
        self.render()

    def render(self, event=None):
        if self.data is None:
            return
        choice = [s.get() for s in self.selectors]
        delta = ""
        if all(choice):
            try:
                pair = tuple(map(int, choice))
                delta = (compare(self.data, *pair) + "\n\n"
                         + harmony.comparison(self.data, self.ballots, *pair) + "\n\n")
            except InvalidExport as exc:
                delta = f"{exc}\n\n"
        self.display(delta + preview(self.data))

    def save(self):
        if self.data is None:
            return
        try:
            record, message = store.save_snapshot(self.data, self.db)
            ballots = store.ratings(record, self.db)
        except InvalidExport as exc:
            self.status.set(str(exc))
        except (OSError, sqlite3.Error):
            self.status.set("로컬 저장 실패 · 위치와 접근 권한을 확인하세요.")
        else:
            self.record, self.ballots = record, ballots
            keep = self.sheet.sample.get()
            self.sheet.reset([s.sample for s in self.data.samples if s.observations],
                             int(keep) if keep else None)
            self.render()
            self.save_button.configure(state="disabled")
            self.refresh()
            self.status.set(message)


def launch(demo):
    root = tk.Tk()
    Viewer(root, demo, store.default_db())
    root.mainloop()
