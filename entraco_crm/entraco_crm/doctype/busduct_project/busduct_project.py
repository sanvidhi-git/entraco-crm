# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Busduct Project — the original client project. Many contractors / OEMs enquire for the same project;
each enquiry links here so the team sees, in one place, who has asked, who was quoted and who won.

The project also holds the client's full busduct BOQ. A contractor's enquiry may cover all of it or only
some lines (Busduct Enquiry Item.project_boq_row points back to the BOQ line). When the client's design
changes, the BOQ is edited and the change is recorded as the next design revision; enquiries stay on the
design revision they were quoted on until that party asks for a revised offer."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, nowdate

BOQ_COMPARE = ("boq_ref", "product_type", "rating_amp", "conductor", "voltage", "ip_rating", "configuration", "quantity", "uom",
	"item_code", "metal_kg_per_unit", "bom", "line_status", "description")


class BusductProject(Document):
	def onload(self):
		if not self.is_new():
			from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import get_project_enquiries

			self.set_onload("enquiries", get_project_enquiries(self.name))
			self.set_onload("boq_coverage", boq_coverage(self))

	def validate(self):
		self.project_name = (self.project_name or "").strip()
		dupe = frappe.db.get_value(
			"Busduct Project",
			{"project_name": self.project_name, "location": self.location or "", "name": ("!=", self.name or "")},
		)
		if dupe and self.is_new():
			frappe.msgprint(
				_("Project {0} at {1} is already registered as {2}").format(
					frappe.bold(self.project_name), self.location or "-", dupe
				),
				indicator="orange",
				title=_("Possible Duplicate"),
			)
		self.validate_boq()
		self.mark_boq_changes()

	# ------------------------------------------------------------------ BOQ
	def validate_boq(self):
		seen = set()
		for row in self.boq_items:
			row.boq_ref = (row.boq_ref or "").strip()
			if row.boq_ref in seen:
				frappe.throw(_("BOQ Ref. {0} appears twice in the project BOQ").format(frappe.bold(row.boq_ref)))
			seen.add(row.boq_ref)
			row.line_status = row.line_status or "Active"
		before = self.get_doc_before_save()
		if not before:
			return
		kept = {r.name for r in self.boq_items}
		removed = [r for r in before.boq_items if r.name not in kept]
		if removed:
			used = frappe.get_all("Busduct Enquiry Item", filters={"project_boq_row": ("in", [r.name for r in removed]),
				"parenttype": "Busduct Enquiry"}, fields=["parent", "boq_ref"])
			if used:
				frappe.throw(_("BOQ line(s) {0} are already in enquiries ({1}). Set their Line Status to Deleted instead of removing them.")
					.format(", ".join(sorted({u.boq_ref or "" for u in used})), ", ".join(sorted({u.parent for u in used}))),
					title=_("BOQ Line in Use"))

	def mark_boq_changes(self):
		"""Once enquiries exist, a BOQ edit is a design change: flag the line until the change is recorded as a revision."""
		before = self.get_doc_before_save()
		if not before or not frappe.db.exists("Busduct Enquiry", {"busduct_project": self.name}):
			return
		old = {r.name: r for r in before.boq_items}
		for row in self.boq_items:
			prev = old.get(row.name)
			if not prev:
				row.pending_change = row.pending_change or "Added"
			elif row.line_status == "Deleted" and prev.line_status != "Deleted":
				row.pending_change = "Deleted"
			elif any(_differs(row.get(f), prev.get(f)) for f in BOQ_COMPARE):
				row.pending_change = row.pending_change or "Changed"

	@frappe.whitelist()
	def record_design_change(self, description, reference=None, revision_date=None):
		"""Close the pending BOQ edits as the next design revision and list the enquiries that quoted those lines.
		Those enquiries are not changed: each party stays on its revision until it asks for a revised offer."""
		frappe.only_for(("Sales User", "Sales Manager", "CRM Design Engineer", "System Manager"))
		pending = [r for r in self.boq_items if r.pending_change]
		if not pending:
			frappe.throw(_("Edit the project BOQ first (change, add or mark lines Deleted), save, then record the design change."),
				title=_("No BOQ Change"))
		rev = cint(self.design_revision) + 1
		changed = []
		for row in pending:
			changed.append(f"{row.boq_ref} ({row.pending_change})")
			if row.pending_change == "Added":
				row.added_in_rev = rev
			row.changed_in_rev = rev
			row.pending_change = None
		affected = sorted(set(frappe.get_all("Busduct Enquiry Item", filters={"parenttype": "Busduct Enquiry",
			"project_boq_row": ("in", [r.name for r in pending])}, pluck="parent")))
		affected = [e for e in affected if frappe.db.get_value("Busduct Enquiry", e, "status") not in ("Lost", "Cancelled", "Regretted")]
		self.design_revision = rev
		self.design_revision_date = revision_date or nowdate()
		self.append("design_revisions", {
			"revision": rev, "revision_date": self.design_revision_date, "reference": reference, "description": description,
			"changed_lines": ", ".join(changed), "affected_enquiries": ", ".join(affected), "recorded_by": frappe.session.user,
		})
		self.save()
		from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_enquiry

		for name in frappe.get_all("Busduct Enquiry", filters={"busduct_project": self.name}, pluck="name"):
			refresh_enquiry(name)
		return {"revision": rev, "changed": changed, "affected": affected}


def _differs(a, b):
	if isinstance(a, (int, float)) or isinstance(b, (int, float)):
		return abs(flt(a) - flt(b)) > 1e-9
	return (a or "") != (b or "")


def active_boq(project):
	return [r for r in project.boq_items if (r.line_status or "Active") == "Active" and r.pending_change != "Added"]


def boq_at_revision(project, rev):
	"""The BOQ lines in force at design revision `rev`: added by then, and not yet deleted by then."""
	lines = []
	for r in project.boq_items:
		if r.pending_change == "Added" or cint(r.added_in_rev) > rev:
			continue
		deleted_by_then = (r.line_status == "Deleted" and cint(r.changed_in_rev) <= rev and r.pending_change != "Deleted")
		if not deleted_by_then:
			lines.append(r)
	return lines


def boq_coverage(project):
	"""Which BOQ lines each enquiry covers, at which design revision, and whether a later design change touches it."""
	if not project.boq_items:
		return {}
	lines = [{"name": r.name, "boq_ref": r.boq_ref, "product_type": r.product_type, "rating_amp": r.rating_amp,
		"quantity": r.quantity, "uom": r.uom, "line_status": r.line_status, "changed_in_rev": cint(r.changed_in_rev),
		"pending_change": r.pending_change} for r in project.boq_items]
	enquiries = frappe.get_all("Busduct Enquiry", filters={"busduct_project": project.name, "status": ("not in", ("Cancelled",))},
		fields=["name", "customer_name", "status", "design_revision", "quotation", "quotation_revision", "boq_coverage",
			"revision_status"], order_by="enquiry_date, name")
	items = frappe.get_all("Busduct Enquiry Item", filters={"parenttype": "Busduct Enquiry",
		"parent": ("in", [e.name for e in enquiries] or [""]), "project_boq_row": ("is", "set")},
		fields=["parent", "project_boq_row", "quantity", "boq_revision"])
	cover = {}
	for i in items:
		cover.setdefault(i.parent, {})[i.project_boq_row] = {"quantity": i.quantity, "boq_revision": cint(i.boq_revision)}
	for e in enquiries:
		e["lines"] = cover.get(e.name, {})
	return {"lines": lines, "enquiries": enquiries, "design_revision": cint(project.design_revision)}


@frappe.whitelist()
def get_project_boq(busduct_project):
	frappe.has_permission("Busduct Project", doc=busduct_project, throw=True)
	project = frappe.get_doc("Busduct Project", busduct_project)
	return {"design_revision": cint(project.design_revision),
		"lines": [r.as_dict() for r in active_boq(project)]}
