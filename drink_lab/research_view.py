"""Offline study browser, joint sensory analysis and what-if comparisons."""

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from . import evidence, harmony, integrated, simulation
from .intake import InvalidExport


def _line(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=(0, 7))
    return frame


def _choice(parent, title, values, callback, width=10):
    if title:
        ttk.Label(parent, text=title).pack(side="left", padx=(0, 4))
    box = ttk.Combobox(parent, values=values, width=width, state="readonly")
    box.pack(side="left", padx=(0, 10))
    if values:
        box.current(0)
    box.bind("<<ComboboxSelected>>", callback)
    return box


def _report(parent):
    box = ScrolledText(parent, wrap="word", padx=12, pady=10, relief="flat",
                       width=1, height=5, font=("맑은 고딕", 10), spacing3=5)
    box.pack(fill="both", expand=True)
    return box


def _show(box, text):
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("1.0", text)
    box.configure(state="disabled")
    box.yview_moveto(0)


class Research:
    def __init__(self, viewer):
        self.viewer = viewer
        self.joint = ttk.Frame(viewer.tabs, padding=10)
        viewer.tabs.add(self.joint, text="  통합 분석  ")
        top = _line(self.joint)
        self.sample = _choice(top, "시료", (), self.choose_terms, 7)
        ttk.Button(top, text="통합 예시", command=self.demo).pack(side="right")
        self.related = ttk.Button(top, text="관련 논문", command=self.show_related)
        self.related.pack(side="right", padx=6)
        inputs = _line(self.joint)
        self.axes = [_choice(inputs, axis, (), self.refresh, 14) for axis in integrated.AXES]
        self.report = _report(self.joint)
        self.trial = Trial(viewer)
        self.library = Library(viewer.tabs, self.trial)
        self.reset([])

    def demo(self):
        self.viewer.load(integrated.example, "가상 33배치 · 자극이 강할수록 조화 점수가 낮도록 설정한 예시")
        self.viewer.tabs.select(self.joint)

    def reset(self, choices):
        self.sample.configure(values=choices)
        self.sample.set(choices[0] if choices else "")
        self.trial.reset(choices)
        self.choose_terms()

    def choose_terms(self, event=None):
        groups = {}
        if self.sample.get():
            groups = integrated.axes(harmony.tasting(self.viewer.data, int(self.sample.get())))
        for axis, box in zip(integrated.AXES, self.axes):
            group = groups.get(axis, {})
            keys = harmony.choices(group)
            box.configure(values=keys)
            box.set(keys[0] if keys else "")
        self.refresh()

    def refresh(self, event=None):
        if self.trial.mode.current() == 3:
            self.trial.run()
        self.matches = []
        if self.sample.get():
            n = int(self.sample.get())
            terms = tuple(box.get() or None for box in self.axes)
            data = self.viewer.data
            text = integrated.describe(data, self.viewer.ballots, n, terms)
            self.matches = evidence.related(harmony.tasting(data, n).category, [t for t in terms if t])
        else:
            text = ("파일을 열거나 ‘통합 예시’를 선택하세요.\n\n"
                    "향·맛·자극에서 강도가 가장 높은 항목을 먼저 표시합니다. 목록에서 바꿀 수 있습니다.\n"
                    "조화와 전체 선호는 ‘향·맛 조화 분석’에서 직접 평가합니다.")
        self.related.configure(state="normal" if self.matches else "disabled")
        _show(self.report, text)

    def show_related(self):
        self.library.query.set("")
        self.library.category.current(0)
        self.library.display(self.matches, "선택한 시료와 관련된 논문")
        self.viewer.tabs.select(self.library)


class Library(ttk.Frame):
    def __init__(self, tabs, trial):
        super().__init__(tabs, padding=10)
        self.trial = trial
        tabs.add(self, text="  논문·성분  ")
        top = _line(self)
        kinds = sorted({s.category for s in evidence.STUDIES} - {"공통"})
        self.category = _choice(top, "주종", ["전체", *kinds], self.search)
        self.query = tk.StringVar(self)
        ttk.Button(top, text="전체 보기", command=self.clear).pack(side="right", padx=6)
        ttk.Entry(top, textvariable=self.query).pack(side="left", fill="x", expand=True)
        actions = _line(self)
        self.count = ttk.Label(actions)
        self.count.pack(side="left")
        self.simulate = ttk.Button(actions, text="논문 조건 비교", command=self.open_trial)
        self.simulate.pack(side="right")
        body = _line(self)
        self.listing = tk.Listbox(body, height=6, exportselection=False, borderwidth=0,
                                  font=("맑은 고딕", 10), activestyle="none")
        scroll = ttk.Scrollbar(body, command=self.listing.yview)
        scroll.pack(side="right", fill="y")
        self.listing.configure(yscrollcommand=scroll.set)
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<<ListboxSelect>>", self.detail)
        self.report = _report(self)
        self.query.trace_add("write", self.search)
        self.search()

    def clear(self):
        self.category.current(0)
        self.query.set("")

    def search(self, *_):
        kind = self.category.get() if self.category.current() else ""
        self.display(evidence.search(self.query.get(), kind), "검색 결과")

    def display(self, studies, label):
        self.matches = studies
        self.count.configure(text=f"{label} {len(studies)}편   ·   검색 예시   감귤 향과 쓴맛 / linalool / 에탄올 / B7")
        self.listing.delete(0, "end")
        for s in studies:
            self.listing.insert("end", f"{s.code}    {s.category}    {s.title}")
        if studies:
            self.listing.selection_set(0)
            self.listing.see(0)
        self.detail()

    def detail(self, event=None):
        selected = self.listing.curselection()
        study = self.matches[selected[0]] if selected else None
        self.mode = {"B6": 0, "B7": 1}.get(study.code if study else None)
        self.simulate.configure(state="normal" if self.mode is not None else "disabled")
        text = evidence.render(study) if study else "검색어를 줄이거나 주종을 바꿔 보세요."
        _show(self.report, text)

    def open_trial(self):
        if self.mode is not None:
            self.trial.mode.current(self.mode)
            self.trial.switch()
            self.master.select(self.trial)


class Trial(ttk.Frame):
    MODES = ("캐스케이드 홉 양", "라거 품종·공정", "가상 시료 4조건", "내 시료 4조건")

    def __init__(self, viewer):
        super().__init__(viewer.tabs, padding=10)
        viewer.tabs.add(self, text="  가상 실험  ")
        self.viewer = viewer
        self.mode = _choice(_line(self), "비교 방법", self.MODES, self.switch, 23)
        controls = _line(self)
        self.doses = ttk.Frame(controls)
        self.rates = []
        for label, initial in (("기준", "386"), ("변경", "800")):
            ttk.Label(self.doses, text=label).pack(side="left")
            value = tk.StringVar(self, initial)
            ttk.Entry(self.doses, textvariable=value, width=9).pack(side="left", padx=6)
            self.rates.append(value)
            value.trace_add("write", self.run)
        ttk.Label(self.doses, text="g/hL   ·   연구 범위 0~1600").pack(side="left")
        self.lager = ttk.Frame(controls)
        self.pairs = []
        for i, label in enumerate(("기준", "변경")):
            line = _line(self.lager)
            for title, options in ((label, simulation.VARIETIES), ("공정", simulation.METHODS)):
                box = _choice(line, title, options, self.run, 18)
                box.current(i)
                self.pairs.append(box)
        self.assign = ttk.Frame(controls)
        self.roles = [_choice(self.assign, t, (), self.run, 6) for t in ("기준", "원료만", "공정만", "둘 다")]
        self.levels = ttk.Frame(controls)
        self.sliders = []
        for title in ("원료 변화 (%)", "공정 변화 (%)"):
            ttk.Label(self.levels, text=title).pack(side="left")
            scale = tk.Scale(self.levels, from_=0, to=100, orient="horizontal",
                             resolution=1, length=145, highlightthickness=0)
            scale.set(50)
            scale.configure(command=self.run)
            scale.pack(side="left", padx=(5, 14))
            self.sliders.append(scale)
        self.heading = ttk.Label(self, wraplength=650, font=("맑은 고딕", 10, "bold"))
        self.heading.pack(fill="x", pady=(0, 7))
        grid = _line(self)
        widths = {"항목": 175, "기준": 75, "변경": 75, "차이": 75, "교호작용": 85, "단위": 65}
        self.table = ttk.Treeview(grid, columns=list(widths), show="headings", height=7)
        for name, width in widths.items():
            self.table.heading(name, text=name)
            self.table.column(name, width=width, anchor="w" if name == "항목" else "center")
        bar = ttk.Scrollbar(grid, command=self.table.yview)
        bar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill="x")
        self.notes = _report(self)
        self.switch()

    def reset(self, choices):
        for box in self.roles:
            box.configure(values=choices)
            box.set("")

    def switch(self, *_):
        mode = self.mode.current()
        for pane in (self.doses, self.lager, self.assign, self.levels):
            pane.pack_forget()
        panes = ((self.doses,), (self.lager,), (self.levels,), (self.assign, self.levels))
        for pane in panes[mode]:
            pane.pack(fill="x")
        self.run()

    def calculate(self):
        mode = self.mode.current()
        if mode == 0:
            return simulation.cascade(*(float(v.get()) for v in self.rates))
        if mode == 1:
            return simulation.lager(*(box.get() for box in self.pairs))
        levels = [s.get() for s in self.sliders]
        if mode == 2:
            return simulation.personal(simulation.example(), {}, [1, 2, 3, 4], *levels)
        if not all(box.get() for box in self.roles):
            raise InvalidExport("파일을 열고 네 조건에 해당하는 시료를 직접 지정하세요.")
        return simulation.personal(self.viewer.data, self.viewer.ballots,
                                   [int(b.get()) for b in self.roles], *levels)

    def run(self, *_):
        self.table.delete(*self.table.get_children())
        try:
            result = self.calculate()
        except ValueError as exc:
            self.heading.configure(text="비교 보류")
            _show(self.notes, str(exc) if isinstance(exc, InvalidExport) else "홉 양을 숫자로 입력하세요.")
            return
        self.heading.configure(text=result.title + "\n" + result.caption)
        for m in result.metrics:
            interaction = "—" if m.interaction is None else f"{round(m.interaction, 8) or 0:+.2f}"
            self.table.insert("", "end", values=(m.name, f"{m.base:.2f}", f"{m.candidate:.2f}",
                                                f"{round(m.change, 8) or 0:+.2f}", interaction, m.unit))
        _show(self.notes, "\n".join((*result.notes, simulation.WARNING)))
