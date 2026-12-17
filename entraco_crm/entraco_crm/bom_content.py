"""Material content of an index-linked line from a BOM (SAL-02, calculated).

The BOM is exploded to its raw materials. Each raw material that is mapped to a Price Index on its Item
(Purchase Price Index, with index units per stock unit) adds its quantity to that index; a bought-in part with its
own Index Materials table adds those. The sum per unit of the BOM item (BOM quantity) is the line's content per
unit, e.g. per metre: copper 40 kg, CRCA 12 kg, epoxy 0.5 kg. Raw materials mapped to nothing are reported."""

import frappe
from frappe import _
from frappe.utils import flt


def bom_content(bom):
	"""({material: qty per unit of the BOM item}, [unmapped item codes])."""
	b = frappe.get_doc("BOM", bom)
	if b.docstatus == 2 or not b.is_active:
		frappe.throw(_("BOM {0} is not active").format(bom))
	per = flt(b.quantity) or 1
	rows = b.exploded_items or b.items
	content, unmapped = {}, []
	for r in rows:
		qty = flt(r.stock_qty) / per
		item = frappe.get_cached_value("Item", r.item_code, ["purchase_price_index", "index_uom_factor"], as_dict=True) or {}
		if item.get("purchase_price_index"):
			index = item["purchase_price_index"]
			content[index] = content.get(index, 0) + qty * (flt(item.get("index_uom_factor")) or 1)
			continue
		template = frappe.get_all("Item Index Material", filters={"parent": r.item_code, "parenttype": "Item"},
			fields=["material", "qty_per_unit"])
		if template:
			for t in template:
				content[t.material] = content.get(t.material, 0) + qty * flt(t.qty_per_unit)
		elif r.item_code not in unmapped:
			unmapped.append(r.item_code)
	if not content:
		frappe.throw(_("No raw material of BOM {0} is mapped to a price index. Set Purchase Price Index on the raw material items.").format(bom),
			title=_("No Indexed Material in BOM"))
	return {k: round(v, 6) for k, v in content.items()}, unmapped


@frappe.whitelist()
def get_bom_content(bom):
	frappe.has_permission("BOM", "read", bom, throw=True)
	content, unmapped = bom_content(bom)
	return {"content": content, "unmapped": unmapped}


@frappe.whitelist()
def load_content_from_bom(quotation, line_no=None, bom=None):
	"""Set the BOM of a line (or use the BOM already on each line) and replace that content with the BOM's."""
	from frappe.utils import cint

	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be re-priced; amend a submitted one"))
	lines = [r for r in doc.items if cint(r.get("metal_linked")) and (not line_no or r.idx == cint(line_no))]
	if bom:
		for r in lines:
			r.content_bom = bom
	keys = {r.line_key for r in lines if r.get("content_bom")}
	if not keys:
		frappe.throw(_("Choose a BOM for the line"))
	doc.set("material_content", [c for c in doc.material_content if c.line_key not in keys])
	doc.save()
	return [(c.line_no, c.material, c.qty_per_unit) for c in doc.material_content if c.line_key in keys]
