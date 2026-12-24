#! python3
# -*- coding: utf-8 -*-
"""Set Type Marks on the types of the selected elements (any model category)."""
import re

import clr
clr.AddReference("System.Windows.Forms")
clr.AddReference("System.Drawing")
from System.Windows.Forms import (Form, Label, TextBox, ComboBox, ComboBoxStyle,
                                  Button, DialogResult, MessageBox, ScrollBars,
                                  FormStartPosition, FormBorderStyle)
from System.Drawing import Point, Size, Font

from Autodesk.Revit.DB import (BuiltInParameter, CategoryType, ElementType,
                              StorageType, Transaction)

TITLE = "Type Marks"
NONE = "(none)"
NUMBERED = "Number by size: base.1, base.2 ..."
SAME = "Same mark for all selected types"
NO_PATTERN = re.compile(r"(?<![A-Za-z])NO(?![A-Za-z])", re.IGNORECASE)


# ---------- numbering logic ----------
def number_types(rows, base):
    """rows: dicts with 'category', 'fire', 'width', 'height' (mm or None), 'name'.

    Order: category, without NO first, width, height. Fire rating does not
    change the number. Types with no size at all get one number each.
    """
    def key(r):
        w, h = r["width"], r["height"]
        unsized = w is None and h is None
        return (r["category"], bool(NO_PATTERN.search(r["fire"])),
                unsized, w or 0, h or 0, r["name"] if unsized else "")

    ordered = sorted(rows, key=lambda r: (key(r), r["fire"], r["name"]))
    index, last = 0, None
    for r in ordered:
        if key(r) != last:
            index, last = index + 1, key(r)
        r["mark"] = "{}.{}".format(base, index)
    return ordered


# ---------- Revit helpers ----------
def text_of(param):
    if param is None:
        return ""
    if param.StorageType == StorageType.String:
        return param.AsString() or ""
    return param.AsValueString() or ""


def read_value(symbol, instances, name, getter):
    """Value from the type, else from its instances if they all agree."""
    if name == NONE:
        return getter(None)
    param = symbol.LookupParameter(name)
    if param is not None:
        return getter(param)
    values = set(getter(e.LookupParameter(name)) for e in instances)
    if len(values) > 1:
        raise ValueError("instances have different '{}' values".format(name))
    return values.pop() if values else getter(None)


def mm(param):
    if param is None or param.StorageType != StorageType.Double or not param.HasValue:
        return None
    return int(round(param.AsDouble() * 304.8))


def default_name(names, candidates):
    for c in candidates:
        for n in names:
            if n.lower() == c.lower():
                return n
    return None


# ---------- dialogs ----------
def make_form(width, height):
    form = Form()
    form.Text = TITLE
    form.ClientSize = Size(width, height)
    form.StartPosition = FormStartPosition.CenterScreen
    form.FormBorderStyle = FormBorderStyle.FixedDialog
    form.MaximizeBox = False
    form.MinimizeBox = False
    return form


def add(form, control, x, y, w, h=24):
    control.Location = Point(x, y)
    control.Size = Size(w, h)
    form.Controls.Add(control)
    return control


def add_ok_cancel(form, ok_text, y):
    ok, cancel = Button(), Button()
    ok.Text, cancel.Text = ok_text, "Cancel"
    ok.DialogResult, cancel.DialogResult = DialogResult.OK, DialogResult.Cancel
    add(form, ok, form.ClientSize.Width - 190, y, 85, 28)
    add(form, cancel, form.ClientSize.Width - 97, y, 85, 28)
    form.AcceptButton, form.CancelButton = ok, cancel


def ask_settings(names):
    form = make_form(440, 240)
    labels = ["Mode", "Type mark (or base)", "Fire resistance parameter",
              "Width parameter", "Height parameter"]
    for i, caption in enumerate(labels):
        label = Label()
        label.Text = caption
        add(form, label, 12, 16 + i * 34, 160)

    def drop_down(items, selected, row):
        combo = ComboBox()
        combo.DropDownStyle = ComboBoxStyle.DropDownList
        for item in items:
            combo.Items.Add(item)
        combo.SelectedItem = selected
        return add(form, combo, 180, 12 + row * 34, 248)

    mode = drop_down([NUMBERED, SAME], NUMBERED, 0)
    mark = add(form, TextBox(), 180, 46, 248)
    defaults = [["Fire Rating", "Fire Resistance"], ["Width"], ["Height"]]
    combos = [drop_down([NONE] + names, default_name(names, c) or NONE, i + 2)
              for i, c in enumerate(defaults)]

    add_ok_cancel(form, "Preview", 196)
    if form.ShowDialog() != DialogResult.OK:
        return None
    value = mark.Text.strip()
    if not value:
        MessageBox.Show("Type a type mark first.", TITLE)
        return None
    same = str(mode.SelectedItem) == SAME
    return [same, value] + [str(c.SelectedItem) for c in combos]


def confirm(rows, skipped):
    form = make_form(820, 430)
    box = TextBox()
    box.Multiline = True
    box.ReadOnly = True
    box.WordWrap = False
    box.ScrollBars = ScrollBars.Both
    box.Font = Font("Consolas", 9.0)
    line = "{:<10} {:<10} {:<16} {:<14} {:<12} {}"
    lines = [line.format("New", "Old", "Category", "Size (mm)", "Fire",
                         "Family : Type")]
    for r in rows:
        size = "{}x{}".format(*["-" if v is None else v
                                for v in (r["width"], r["height"])])
        lines.append(line.format(r["mark"], r["old"], r["category"], size,
                                 r["fire"], r["name"]))
    if skipped:
        lines += ["", "Skipped (no editable Type Mark):"] + sorted(skipped)
    box.Text = "\r\n".join(lines)
    add(form, box, 12, 12, 796, 370)
    add_ok_cancel(form, "Apply", 392)
    box.Select(0, 0)
    return form.ShowDialog() == DialogResult.OK


# ---------- main ----------
def main():
    uidoc = __revit__.ActiveUIDocument
    doc = uidoc.Document

    types, instances, skipped = {}, {}, set()
    for eid in uidoc.Selection.GetElementIds():
        element = doc.GetElement(eid)
        # Types picked in the Project Browser are already types
        is_type = isinstance(element, ElementType)
        symbol = element if is_type else doc.GetElement(element.GetTypeId())
        if symbol is None:
            continue
        category = symbol.Category
        if category is None or category.CategoryType != CategoryType.Model:
            continue
        types[symbol.Id.Value] = symbol
        found = instances.setdefault(symbol.Id.Value, [])
        if not is_type:
            found.append(element)

    rows, names = [], set()
    for key, symbol in types.items():
        type_name = text_of(symbol.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM))
        name = "{} : {}".format(symbol.FamilyName, type_name)
        mark_param = symbol.get_Parameter(BuiltInParameter.ALL_MODEL_TYPE_MARK)
        if mark_param is None or mark_param.IsReadOnly:
            skipped.add(name)
            continue
        for element in [symbol] + instances[key][:1]:
            names.update(p.Definition.Name for p in element.Parameters)
        rows.append({"key": key, "symbol": symbol, "name": name,
                     "category": symbol.Category.Name,
                     "old": text_of(mark_param), "param": mark_param})

    if not rows:
        MessageBox.Show("Select elements that have a Type Mark, then run the tool.",
                        TITLE)
        return

    settings = ask_settings(sorted(names))
    if settings is None:
        return
    same, value, fire_name, width_name, height_name = settings

    problems = []
    for r in rows:
        try:
            args = (r["symbol"], instances[r["key"]])
            r["fire"] = read_value(*args, fire_name, text_of).strip()
            r["width"] = read_value(*args, width_name, mm)
            r["height"] = read_value(*args, height_name, mm)
        except ValueError as error:
            if not same:
                problems.append("{}: {}".format(r["name"], error))
            r.update(fire="", width=None, height=None)

    # Stop on any problem, otherwise the numbering would shift
    if problems:
        MessageBox.Show("Nothing was changed:\n\n" + "\n".join(problems[:20]), TITLE)
        return

    if same:
        for r in rows:
            r["mark"] = value
        rows.sort(key=lambda r: (r["category"], r["name"]))
    else:
        rows = number_types(rows, value.rstrip("."))
    if not confirm(rows, skipped):
        return

    transaction = Transaction(doc, TITLE)
    transaction.Start()
    try:
        for r in rows:
            r["param"].Set(r["mark"])
        transaction.Commit()
    except Exception:
        transaction.RollBack()
        raise


if __name__ == "__main__":
    main()
