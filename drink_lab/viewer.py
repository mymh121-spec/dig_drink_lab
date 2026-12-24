"""Tk viewer. Opening a file is read-only until the user chooses to save it."""

import sqlite3
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from . import harmony, store, trigeminal
from .fusion_demo import example
from .harmony_view import Worksheet
from .intake import InvalidExport, read_export
from .report import compare, preview
from .research_view import Research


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
        self.stimulus = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.stimulus, text="  삼차신경 감각  ")
        control = ttk.Frame(self.stimulus)
        control.pack(fill="x")
        self.stim_selectors = []
        for label in ("시료", "비교 시료 (선택)"):
            ttk.Label(control, text=label).pack(side="left")
            box = ttk.Combobox(control, width=9, state="readonly")
            box.pack(side="left", padx=(6, 16))
            box.bind("<<ComboboxSelected>>", self.render_stimulus)
            self.stim_selectors.append(box)
        ttk.Button(control, text="자극 구분 예시", command=self.stimulus_demo).pack(side="right")
        ttk.Label(self.stimulus, text="향신료 향과 입안 자극을 구분합니다. 도수와 원료 출처는 분석용 CSV에서 확인할 수 있습니다.",
                  wraplength=660).pack(anchor="w", pady=10)
        self.stim_text = ScrolledText(self.stimulus, wrap="word", padx=14, pady=12, relief="flat",
                                      font=("맑은 고딕", 11), spacing3=5)
        self.stim_text.pack(fill="both", expand=True)
        self.reset_stimulus([])
        self.research = Research(self)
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
                     "‘삼차신경 감각’에서 매운맛과 알코올 자극의 단서를 살펴보세요.\n"
                     "‘통합 분석’에서 자극을 함께 고려하고 ‘논문·성분’과 ‘가상 실험’에서 조건을 비교하세요.\n"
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

    def stimulus_demo(self):
        self.history.set("자극 구분 예시")
        self.load(lambda: (trigeminal.example(), {}), "가상 시료 5개 · 5번과 2번은 향신료, 5번과 3번은 도수가 다릅니다.")
        self.tabs.select(self.stimulus)

    def reset_stimulus(self, choices):
        first, second = self.stim_selectors
        first.configure(values=choices)
        second.configure(values=("", *choices))
        first.set(choices[0] if choices else "")
        second.set("")
        self.render_stimulus()

    def render_stimulus(self, event=None):
        first, second = (box.get() for box in self.stim_selectors)
        if not first or self.data is None:
            text = "시음 기록이 있는 파일을 열거나 ‘자극 구분 예시’를 선택하세요."
        else:
            text = trigeminal.describe(self.data, int(first))
            if second and second != first:
                a, b = (harmony.tasting(self.data, int(n)) for n in (first, second))
                text += "\n\n" + "\n".join(trigeminal.contrast(a, b))
                text += "\n\n" + trigeminal.describe(self.data, int(second))
            elif second:
                text += "\n\n다른 시료를 선택하세요."
        self.stim_text.configure(state="normal")
        self.stim_text.delete("1.0", "end")
        self.stim_text.insert("end", text)
        self.stim_text.configure(state="disabled")
        self.stim_text.yview_moveto(0)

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
        self.reset_stimulus([])
        self.research.reset([])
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
        self.reset_stimulus(choices)
        self.research.reset(choices)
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
            self.research.refresh()
            self.save_button.configure(state="disabled")
            self.refresh()
            self.status.set(message)


def launch(demo):
    root = tk.Tk()
    Viewer(root, demo, store.default_db())
    root.mainloop()
