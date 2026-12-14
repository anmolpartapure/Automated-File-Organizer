"""Tkinter front end. All disk work runs off the GUI thread."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, font
from pathlib import Path

from organizer import Entry, Result, REPORTS, preview, run

BG = "#F3F5FA"
WHITE = "#FFFFFF"
INK = "#18243D"
MUTED = "#576681"
LINE = "#DBE1ED"
BLUE = "#5145D9"
PALE = "#EEECFF"
GREEN = "#08785F"
RED = "#AE343F"
INTERVAL = 30
FACE = "Segoe UI"


def label(parent, text, size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                    font=(FACE, size, "bold" if bold else "normal"),
                    bd=0, padx=0, pady=0, **kw)


def button(parent, text, command, primary=False):
    bg, fg, hover = (BLUE, WHITE, "#4135B8") if primary else ("#E9EDF7", INK, "#DFE5F3")
    b = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                  font=(FACE, 10, "bold"), activebackground=hover,
                  activeforeground=fg, disabledforeground="#95A0B8", relief="flat",
                  bd=0, padx=19, pady=10, cursor="hand2", takefocus=True)
    b.bind("<Enter>", lambda e: b.config(bg=hover) if b["state"] == "normal" else None)
    b.bind("<Leave>", lambda e: b.config(bg=bg) if b["state"] == "normal" else None)
    return b


def draw_folder(canvas, x, y, scale, back, front):
    def poly(points, color):
        canvas.create_polygon(*[(x+a*scale, y+b*scale) for a, b in points], fill=color)
    poly([(0,3),(3,0),(14,0),(19,5),(38,5),(40,7),(40,29),(37,32),(3,32),(0,29)], back)
    poly([(2,12),(4,10),(41,10),(43,12),(40,30),(38,32),(3,32),(1,30)], front)


def illustration(parent):
    c = tk.Canvas(parent, width=200, height=115, bg=WHITE, highlightthickness=0)
    c.create_oval(35,94,165,106,fill="#ECEEFA",outline="")
    c.create_polygon(50,44,55,40,82,40,92,49,144,49,148,53,146,94,51,94,fill="#4236BA")
    c.create_polygon(64,30,103,20,118,76,78,87,fill="#A7E8D8")
    c.create_polygon(100,23,138,30,128,84,91,74,fill="#FFCE82")
    c.create_rectangle(80,14,120,76,fill=WHITE,outline="#C2C7FA",width=2)
    for i, length in enumerate((22,26,15)):
        c.create_line(87,25+i*7,87+length,25+i*7,fill="#B5B7F1",width=3)
    c.create_polygon(48,60,52,56,150,56,154,60,148,94,143,98,57,98,52,94,fill="#695DEF")
    c.create_line(92,69,110,69,fill="#DAD6FF",width=4,capstyle="round")
    for x,y,r,col in ((37,32,7,"#968BFA"),(160,21,5,"#52C5AC"),(175,70,6,"#FFB850")):
        c.create_polygon(x,y-r,x+2,y-2,x+r,y,x+2,y+2,x,y+r,x-2,y+2,x-r,y,x-2,y-2,fill=col)
    return c


def card(parent):
    frame = tk.Frame(parent, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
    frame.pack(fill="x", padx=30, pady=(0,16))
    return frame


class OrganizerApp:
    def __init__(self, window):
        self.win = window
        window.title("File Organizer")
        window.configure(bg=BG)
        window.geometry(f"1000x{min(720, window.winfo_screenheight()-85)}")
        window.minsize(810, 565)
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.folder = None
        self.plan = []
        self.previous = {}
        self.busy = False
        self.timer = None
        self.events = queue.Queue()
        self.auto = tk.BooleanVar(value=False)
        self.action_count = 0
        self.build()
        self.show_empty("Choose a folder to get started",
                        "Preview where each file will go before you move anything.")
        self.controls()
        window.after(70, self.poll)
        window.bind("<Control-o>", lambda e: self.choose() if not self.busy and not self.auto.get() else None)
        window.bind("<F5>", lambda e: self.scan() if self.folder and not self.busy and not self.auto.get() else None)

    def build(self):
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", padx=30, pady=(23,19))
        icon = tk.Canvas(head, width=50, height=50, bg=BG, highlightthickness=0)
        icon.pack(side="left", padx=(0,14))
        draw_folder(icon, 1, 8, 1.1, "#3A31A1", "#695DEF")
        icon.create_line(20,29,32,29,fill=WHITE,width=3,capstyle="round")
        self.logo = tk.PhotoImage(width=32, height=32)
        for i, (start, stop, color) in enumerate([(3,7,"#3A31A1"),(7,12,BLUE),(12,28,"#695DEF")]):
            self.logo.put(color, to=(1,start,13 if i == 0 else 31,stop))
        self.logo.put(WHITE,to=(11,17,21,19))
        self.win.iconphoto(True,self.logo)
        titles = tk.Frame(head,bg=BG)
        titles.pack(side="left")
        label(titles, "File Organizer", 20, bold=True).pack(anchor="w")
        label(titles, "Sort files into folders by type.", 10, MUTED).pack(anchor="w")
        button(head, "Open reports", self.open_reports).pack(side="right")

        source = card(self.win)
        row = tk.Frame(source,bg=WHITE)
        row.pack(fill="x", padx=20, pady=17)
        self.browse = button(row,"Choose folder",self.choose,True)
        self.browse.pack(side="right",padx=(14,0))
        label(row,"Source folder",11,bold=True).pack(anchor="w")
        self.path = label(row,"No folder selected",10,MUTED,anchor="w")
        self.path.pack(fill="x",pady=(3,0))
        self.path.bind("<Configure>",self.fit_path)
        tk.Frame(source,bg=LINE,height=1).pack(fill="x", padx=20)
        options = tk.Frame(source,bg=WHITE)
        options.pack(fill="x", padx=17,pady=10)
        self.watch = tk.Checkbutton(options,text="Auto-organize",variable=self.auto,
                                    command=self.toggle,bg=WHITE,fg=INK,activebackground=WHITE,
                                    font=(FACE,10,"bold"),cursor="hand2",bd=0)
        self.watch.pack(side="left")
        label(options, f"Check every {INTERVAL} seconds while this window is open", 10, MUTED).pack(side="left",padx=10)
        self.badge = label(options,"OFF",9,MUTED,True)
        self.badge.config(bg=BG,padx=10,pady=3)
        self.badge.pack(side="right",padx=3)

        foot = tk.Frame(self.win,bg=BG)
        foot.pack(side="bottom",fill="x",padx=30,pady=(0,22))
        self.go = button(foot,"Organize files",self.organize,True)
        self.go.pack(side="right",padx=(12,0))
        self.refresh = button(foot,"Refresh preview",self.scan)
        self.refresh.pack(side="right",padx=(10,0))
        self.status = label(foot,"Existing files are kept. Duplicate names get a number.",10,MUTED,
                            anchor="w",justify="left")
        self.status.pack(side="left", fill="x", expand=True)
        self.status.bind("<Configure>",lambda e: self.status.config(wraplength=max(100,e.width-6)))

        body = card(self.win)
        body.pack_configure(expand=True,fill="both")
        bar = tk.Frame(body,bg=WHITE)
        bar.pack(fill="x",padx=20,pady=15)
        self.title = label(bar,"Preview",13,bold=True)
        self.title.pack(side="left")
        self.totals = label(bar,"",10,MUTED)
        self.totals.pack(side="right")
        tk.Frame(body,bg=LINE,height=1).pack(fill="x")
        self.panel = tk.Frame(body,bg=WHITE)
        self.panel.pack(fill="both",expand=True)
        self.empty = tk.Frame(self.panel,bg=WHITE)
        illustration(self.empty).pack()
        self.empty_title = label(self.empty,"",14,bold=True)
        self.empty_title.pack(pady=(5,5))
        self.empty_hint = label(self.empty,"",10,MUTED)
        self.empty_hint.pack()
        self.grid = tk.Frame(self.panel,bg=WHITE)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview",font=(FACE,10),rowheight=36,background=WHITE,
                        foreground=INK,fieldbackground=WHITE,borderwidth=0)
        style.configure("Treeview.Heading",font=(FACE,10,"bold"),background="#F6F8FC",
                        foreground=MUTED,relief="flat",padding=(6,8))
        style.map("Treeview",background=[("selected",PALE)],foreground=[("selected",BLUE)])
        self.table = ttk.Treeview(self.grid,columns=("file","folder","name","action"),
                                  show="headings",selectmode="browse")
        for col,text,width in zip(self.table["columns"],("File","Folder","New filename","Action"),
                                  (250,132,250,145)):
            self.table.heading(col,text=text,anchor="w")
            self.table.column(col,width=width,minwidth=90,anchor="w")
        scroll = ttk.Scrollbar(self.grid,command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.table.pack(side="left",fill="both",expand=True)
        self.table.tag_configure("warn",foreground=RED)
        self.table.tag_configure("rename",foreground=BLUE)
        self.table.tag_configure("done",foreground=GREEN)
        self.table.tag_configure("skip",foreground=MUTED)
        self.table.tag_configure("stripe",background="#F8FAFE")
        self.table.bind("<Double-1>",self.details)
        self.table.bind("<Return>",self.details)

    def fit_path(self,event=None):
        if not self.folder:
            return
        text = str(self.folder)
        f = font.Font(font=self.path["font"])
        width = max(120,self.path.winfo_width()-12)
        if f.measure(text)>width:
            text = text[-max(10,width//5):]
            while len(text)>8 and f.measure("…"+text)>width:
                text = text[1:]
            text = "…"+text
        self.path.config(text=text)

    def show_empty(self,title,hint):
        self.grid.pack_forget()
        self.empty_title.config(text=title)
        self.empty_hint.config(text=hint)
        self.empty.place(relx=.5,rely=.48,anchor="center")

    def display(self,rows,finished=False):
        self.displayed = rows
        self.title.config(text="Run results" if finished else "Preview")
        count = sum(r.status in ("Ready","Moved") for r in rows)
        numbered = sum(r.renamed and r.status in ("Ready","Moved") for r in rows)
        skipped = sum(r.status=="Skipped" for r in rows)
        errors = sum(r.status=="Error" for r in rows)
        parts = [f"{count} {'moved' if finished else 'ready'}", f"{numbered} numbered"]
        if skipped:
            parts.append(f"{skipped} skipped")
        if errors:
            parts.append(f"{errors} errors")
        self.totals.config(text="    •    ".join(parts),fg=RED if errors else MUTED)
        self.table.delete(*self.table.get_children())
        if not rows:
            self.show_empty("No files to organize","Subfolders are left untouched. Refresh after adding files.")
            return
        self.empty.place_forget()
        self.grid.pack(fill="both",expand=True)
        for i,r in enumerate(rows):
            action = r.status
            tag = {"Error":"warn","Skipped":"skip","Moved":"done"}.get(action,"")
            if action == "Ready":
                action = "Move + rename" if r.renamed else "Move"
            if r.renamed and r.status in ("Ready","Moved"):
                tag = "rename"
                if r.status == "Moved":
                    action = "Moved + renamed"
            values = (r.source.name, r.target.parent.name if r.target else "—",
                      r.target.name if r.target else "—", action)
            self.table.insert("","end",iid=str(i),values=values,tags=(tag,"stripe" if i%2 else "plain"))

    def details(self,event):
        selected = self.table.selection()
        if selected:
            r = self.displayed[int(selected[0])]
            text = str(r.source)
            if r.target:
                text += f"\n\nDestination\n{r.target}"
            if r.detail:
                text += "\n\n"+r.detail
            messagebox.showinfo(r.status,text,parent=self.win)

    def say(self,text,color=MUTED):
        self.status.config(text=text,fg=color)

    def controls(self):
        manual = not self.busy and not self.auto.get()
        self.browse.config(state="normal" if manual else "disabled")
        self.refresh.config(state="normal" if manual and self.folder else "disabled")
        self.watch.config(state="normal" if self.folder and not self.busy else "disabled")
        enabled = manual and self.action_count>0
        self.go.config(state="normal" if enabled else "disabled",
                       text=f"Organize {self.action_count} file{'s' if self.action_count!=1 else ''}" if enabled else "Organize files",
                       bg=BLUE if enabled else "#E1E6F1")
        active = self.auto.get()
        self.badge.config(text="ON" if active else "OFF",fg=GREEN if active else MUTED,
                          bg="#E0F7F0" if active else BG)

    def choose(self):
        chosen = filedialog.askdirectory(parent=self.win,title="Choose a folder to organize",mustexist=True)
        if chosen:
            self.folder = Path(chosen)
            self.browse.config(text="Change folder")
            self.fit_path()
            self.scan()

    def scan(self):
        self.start("preview",lambda:preview(self.folder))

    def organize(self):
        if self.action_count and not self.busy:
            self.start("run",lambda:run(self.folder,self.plan,progress=self.progress))

    def progress(self,current,total):
        self.events.put(("progress",f"Processed {current} of {total} files"))

    def toggle(self):
        if self.auto.get():
            if not messagebox.askyesno("Enable auto-organize?",
                    f"Move existing and new files in\n{self.folder}\n\n"
                    f"Files unchanged across two checks {INTERVAL} seconds apart will be sorted. "
                    "Duplicate names get a number. Closing the app stops automatic sorting.",
                    parent=self.win,default="no"):
                self.auto.set(False)
                return
            self.previous = {}
            self.tick()
        else:
            if self.timer:
                self.win.after_cancel(self.timer)
                self.timer = None
            self.scan()
        self.controls()

    def tick(self):
        self.timer = None
        self.start("auto",self.check_auto)

    def check_auto(self):
        rows = preview(self.folder)
        stable = [r for r in rows if r.status=="Ready" and self.previous.get(r.source)==r.signature]
        self.previous = {r.source:r.signature for r in rows if r.status=="Ready"}
        if stable or any(r.status=="Error" for r in rows):
            batch = stable + [r for r in rows if r.status!="Ready"]
            return run(self.folder,batch,mode="Automatic",progress=self.progress)
        return rows

    def start(self,kind,job):
        if self.busy:
            return
        self.busy = True
        self.controls()
        self.say("Organizing files…" if kind=="run" else "Checking folder…",BLUE)
        def worker():
            try:
                self.events.put((kind,job()))
            except Exception as exc:
                # Record unexpected scan failures without moving anything.
                error = Entry(self.folder / "(scan)", "Error", detail=str(exc))
                try:
                    result = run(self.folder,[error],mode="Scan failure")
                    detail = result.error or str(exc)
                except Exception:
                    detail = str(exc)
                self.events.put(("failed",detail))
        threading.Thread(target=worker,daemon=False).start()

    def poll(self):
        try:
            while True:
                kind,value = self.events.get_nowait()
                if kind=="progress":
                    self.say(value,BLUE)
                else:
                    self.finish(kind,value)
        except queue.Empty:
            pass
        finally:
            self.win.after(70,self.poll)

    def finish(self,kind,value):
        self.busy = False
        self.plan = []
        self.action_count = 0
        if kind=="failed" or (isinstance(value,Result) and value.error):
            self.auto.set(False)
            if isinstance(value,Result):
                self.display(value.rows,True)
                reason = value.error
            else:
                self.show_empty("Could not check this folder","Choose another folder or refresh to retry.")
                self.totals.config(text="")
                reason = value
            self.say("Stopped. Review the error and refresh to retry.",RED)
            self.controls()
            messagebox.showerror("File Organizer",reason,parent=self.win)
            return
        if isinstance(value,Result):
            self.display(value.rows,True)
            if any(r.status=="Error" for r in value.rows):
                self.auto.set(False)
                self.say("Finished with errors. Double-click a row for details.",RED)
            else:
                self.say("Report saved. "+("Checking again in 30 seconds." if self.auto.get()
                        else "Refresh to check for new files."),GREEN)
        else:
            self.plan = value
            self.action_count = sum(r.status=="Ready" for r in value)
            self.display(value)
            if self.auto.get():
                self.say("Watching this folder. Next check in 30 seconds.",GREEN)
            elif any(r.status=="Error" for r in value):
                self.say("Some files are blocked. Double-click a row for details.",RED)
            else:
                self.say("Double-click a row for details. Existing files are kept." if value
                         else "Ready to check for new files.")
        self.controls()
        if self.auto.get():
            self.timer = self.win.after(INTERVAL*1000,self.tick)

    def open_reports(self):
        try:
            REPORTS.mkdir(parents=True,exist_ok=True)
            os.startfile(REPORTS)
        except OSError as exc:
            messagebox.showerror("Cannot open reports",str(exc),parent=self.win)

    def close(self):
        if self.busy:
            self.say("Please wait for this operation to finish before closing.",BLUE)
            return
        if self.timer:
            self.win.after_cancel(self.timer)
        self.win.destroy()


if __name__=="__main__":
    root = tk.Tk()
    OrganizerApp(root)
    root.mainloop()
