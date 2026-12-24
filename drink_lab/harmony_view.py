"""Local harmony worksheet. Heatmap cells contain direct ratings only."""

import sqlite3
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from . import harmony, store
from .intake import InvalidExport


class Worksheet(ttk.Frame):
    def __init__(self, parent, viewer):
        super().__init__(parent, padding=10)
        self.viewer = viewer
        row = ttk.Frame(self)
        row.pack(fill="x")
        self.selectors = []
        for label, width in (("시료", 7), ("향", 15), ("맛", 15)):
            ttk.Label(row, text=label).pack(side="left")
            box = ttk.Combobox(row, state="readonly", width=width)
            box.pack(side="left", padx=(5, 12))
            box.bind("<<ComboboxSelected>>", self.refresh_sample if not self.selectors else self.render)
            self.selectors.append(box)
        self.sample, self.aroma, self.taste = self.selectors
        ttk.Button(row, text="조화 실험 예시", command=viewer.fusion_demo).pack(side="right")
        panel = ttk.LabelFrame(self, text=" 직접 평가 · 0점은 최저, 5점은 최고, 빈칸은 미평가 ", padding=6)
        panel.pack(fill="x", pady=8)
        self.fields = {}
        for i, (key, label) in enumerate(harmony.RATINGS.items()):
            r, c = divmod(i, 3)
            ttk.Label(panel, text=label).grid(row=r, column=2*c, padx=4, sticky="w")
            box = ttk.Combobox(panel, values=("", *range(6)), width=5, state="readonly")
            box.grid(row=r, column=2*c+1, sticky="w", padx=(2, 8), pady=2)
            panel.columnconfigure(2*c+1, weight=1)
            self.fields[key] = box
        self.apply_button = ttk.Button(panel, command=self.apply, text="평가 저장")
        self.apply_button.grid(row=0, column=6, rowspan=2, padx=8)
        self.hint = tk.StringVar(self)
        ttk.Label(self, textvariable=self.hint, wraplength=690).pack(anchor="w", pady=(0, 6))
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        board = ttk.Frame(body)
        board.pack(side="left", fill="y", padx=(0, 8))
        self.target = tk.StringVar(self, value="harmony")
        for key in ("harmony", "overall"):
            ttk.Radiobutton(board, variable=self.target, value=key, text=harmony.RATINGS[key],
                            command=self.draw).grid(row=0, column=int(key == "overall"), sticky="w")
        self.chart = tk.Canvas(board, width=290, height=300, bg="#fafbfc", highlightthickness=0)
        self.chart.grid(row=1, column=0, columnspan=2, pady=4, sticky="nsew")
        board.rowconfigure(1, weight=1)
        self.chart.bind("<Configure>", self.draw)
        self.text = ScrolledText(body, wrap="word", width=36, height=8, padx=10, pady=8,
                                 font=("맑은 고딕", 10), relief="flat", spacing3=3)
        self.text.pack(side="left", fill="both", expand=True)
        self.reset([])

    def display(self, value):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", value)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def reset(self, choices, keep=None):
        self.results = {}
        self.current = None
        for box in self.selectors:
            box.set("")
            box.configure(values=())
        for box in self.fields.values():
            box.set("")
            box.configure(state="disabled")
        self.apply_button.configure(state="disabled")
        self.chart.delete("all")
        self.hint.set("시음 파일을 열거나 오른쪽 위의 조화 실험 예시를 선택하세요.")
        self.display("향과 맛이 함께 느껴졌을 때 얼마나 잘 어울렸나요?\n"
                     "조화와 전체 선호를 각각 기록해 보세요.\n\n제품 정보만 있는 시료는 제외합니다.")
        if choices:
            self.sample.configure(values=choices)
            self.sample.current(choices.index(keep) if keep in choices else 0)
            self.refresh_sample()

    def refresh_sample(self, event=None):
        number = int(self.sample.get())
        p = harmony.profile(harmony.tasting(self.viewer.data, number))
        for box, stage in ((self.aroma, "향"), (self.taste, "맛")):
            terms = harmony.choices(p[stage])
            box.set("")
            box.configure(values=terms)
            if terms:
                box.current(0)
        ephemeral = self.viewer.data.demo or self.viewer.data.draft
        enabled = ephemeral or self.viewer.record is not None
        for key, box in self.fields.items():
            box.set(self.viewer.ballots.get(number, {}).get(key, ""))
            box.configure(state="readonly" if enabled else "disabled")
        self.apply_button.configure(text="임시 적용" if ephemeral else "평가 저장",
                                    state="normal" if enabled else "disabled")
        if not enabled:
            self.hint.set("‘이 PC에 저장’을 누르면 이 시료에 대한 평가를 남길 수 있습니다.")
        elif ephemeral:
            self.hint.set("가상 예시·초안은 임시 적용만 가능합니다. 자료를 닫으면 평가도 사라집니다.")
        else:
            self.hint.set("시료 전체를 평가하세요. 다른 시료를 선택하기 전에 ‘평가 저장’을 누르세요.")
        self.render()

    def apply(self):
        number = int(self.sample.get())
        scores = {k: int(box.get()) for k, box in self.fields.items() if box.get() != ""}
        try:
            harmony.validate(scores)
            if self.viewer.record is not None:
                store.rate(self.viewer.record, number, scores, self.viewer.db)
                self.hint.set(f"시료 {number} · 이 PC에 평가를 반영했습니다.")
            elif self.viewer.data.demo or self.viewer.data.draft:
                self.hint.set(f"시료 {number} · 이번 화면에서만 평가를 반영했습니다.")
            else:
                return
        except (OSError, sqlite3.Error, InvalidExport):
            self.hint.set("평가를 저장할 수 없습니다. 저장 기록과 접근 권한을 확인하세요.")
            return
        self.viewer.ballots[number] = scores
        self.viewer.render()
        self.viewer.research.refresh()
        self.render()

    def render(self, event=None):
        number = int(self.sample.get())
        a, t = self.aroma.get(), self.taste.get()
        self.results = {}
        self.current = None
        if a and t:
            p = harmony.profile(harmony.tasting(self.viewer.data, number))
            self.current = (p["향"][a], p["맛"][t])
        self.display(harmony.describe(self.viewer.data, self.viewer.ballots, number,
                                      a if t and a else None, t if t and a else None,
                                      analyses=self.results))
        self.draw()

    def draw(self, event=None):
        canvas = self.chart
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 100 or h < 100:
            return
        text = canvas.create_text
        result = self.results.get(self.target.get())
        if not result or not result.batches:
            text(w/2, h/2, width=w-30, justify="center", fill="#455b6c",
                 text="같은 주종의 배치별 평가가 있으면\n향과 맛의 조합이 표시됩니다.")
            return
        cells = harmony.grid(result)
        xs = sorted(set(range(6)) | {a for a, _ in cells})
        ys = sorted(set(range(6)) | {t for _, t in cells}, reverse=True)
        dx, dy = (w-36)/len(xs), (h-99)/len(ys)
        colors = ("#f1e6d2", "#e1dfb4", "#bdd7ae", "#88c5b0", "#318579", "#145a54")
        text(w/2, 14, text="맛 강도 ↑   ·   칸 안은 평가 중앙값", fill="#294256")
        for i, a in enumerate(xs):
            x = 28+i*dx
            text(x+dx/2, h-60, text=f"{a:g}")
            for j, t in enumerate(ys):
                y = 28+j*dy
                if i == 0:
                    text(13, y+dy/2, text=f"{t:g}")
                cell = cells.get((a, t))
                active = (a, t) == self.current
                canvas.create_rectangle(x+1, y+1, x+dx-1, y+dy-1,
                                        fill=colors[int(cell[0])] if cell else "#e9eef2",
                                        outline="#c64b23" if active else "", width=3 if active else 0)
                if cell:
                    text(x+dx/2, y+dy/2, text=f"{cell[0]:g}", fill="white" if cell[0] >= 4 else "#123145")
        text(w/2, h-38, text="향 강도 →    ·    테두리는 선택 시료")
        text(w/2, h-16, text="회색은 미평가  /  진한 녹색은 높은 점수", fill="#455b6c")
