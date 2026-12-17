# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Busduct Enquiry — format F-SALES-01 (Enquiry Register), one record per enquiry.

The same client project is usually enquired by several EPC / MEP contractors and OEMs (panel builders),
each of whom gets its own offer. Every enquiry therefore links to one Busduct Project (the original
client project) and names its own enquirer. Status is derived from the documents that follow:
clearance -> data sheet -> quotation -> order acknowledgement -> sales order (or lost / on hold)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, date_diff, flt, getdate, nowdate

from entraco_crm.utils.settings import crm_settings

CLOSED_STATUSES = ("Order Received", "Lost", "Regretted", "Cancelled")


class BusductEnquiry(Document):
	def onload(self):
		self.set_onload("related", get_project_enquiries(self.busduct_project, exclude=self.name) if self.busduct_project else [])
		if not self.is_new():
			from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import enquiry_tasks

			self.set_onload("design_tasks", enquiry_tasks(self.name))

	def validate(self):
		self.set_defaults()
		self.set_party_from_customer()
		self.calculate_scope()
		self.set_boq_coverage()
		self.set_follow_up()
		self.set_offer_values()
		self.set_day_counts()
		self.check_duplicate()
		self.set_status()

	# ------------------------------------------------------------------ helpers
	def set_defaults(self):
		s = crm_settings()
		if not self.company:
			self.company = s.default_company or frappe.defaults.get_user_default("Company")
		if not self.sales_office and s.default_sales_office:
			self.sales_office = s.default_sales_office
		if not self.submission_due_date and self.enquiry_date:
			self.submission_due_date = add_days(self.enquiry_date, cint(s.submission_due_days) or 7)
		if not self.sector and self.busduct_project:
			self.sector = frappe.db.get_value("Busduct Project", self.busduct_project, "sector")
		if not self.currency:
			self.currency = "INR"

	def set_party_from_customer(self):
		if self.customer and not self.customer_name:
			self.customer_name = frappe.db.get_value("Customer", self.customer, "customer_name")

	def calculate_scope(self):
		total_mtr, value, ratings = 0.0, 0.0, []
		types = []
		for row in self.items:
			row.currency = self.currency
			row.estimated_amount = flt(row.quantity) * flt(row.estimated_rate)
			value += row.estimated_amount
			if (row.uom or "Mtr") == "Mtr":
				total_mtr += flt(row.quantity)
			if row.rating_amp and f"{row.rating_amp}A" not in ratings:
				ratings.append(f"{row.rating_amp}A")
			if row.product_type and row.product_type not in types:
				types.append(row.product_type)
		self.total_qty_mtr = total_mtr
		self.estimated_value = value
		self.rating_summary = ", ".join(ratings)[:140]
		self.busduct_types = ", ".join(types)

	def set_boq_coverage(self):
		"""Full or partial BOQ, and whether a later design change on the project touches the lines this party enquired for."""
		project = frappe.get_doc("Busduct Project", self.busduct_project) if self.busduct_project else None
		if project and self.is_new() and not self.design_revision:
			self.design_revision = cint(project.design_revision)
		if not project or not project.boq_items:
			self.boq_coverage = "Not from BOQ" if project else None
			self.boq_lines_covered = None
			self.revision_status = None
			return
		from entraco_crm.entraco_crm.doctype.busduct_project.busduct_project import boq_at_revision

		boq = {r.name: r for r in project.boq_items}
		# coverage is judged against the BOQ of the design revision this party was quoted on
		active = [r.name for r in boq_at_revision(project, cint(self.design_revision))]
		covered = {row.project_boq_row for row in self.items if row.project_boq_row in boq}
		n = len(covered & set(active))
		if not covered:
			self.boq_coverage = "Not from BOQ"
		elif active and n == len(active):
			self.boq_coverage = "Full BOQ"
		else:
			self.boq_coverage = "Partial BOQ"
		self.boq_lines_covered = _("{0} of {1}").format(n, len(active)) if covered else None

		rev = cint(self.design_revision)
		touched = sorted({boq[c].boq_ref for c in covered if cint(boq[c].changed_in_rev) > rev})
		open_request = any(r.status == "Open" for r in self.get("revision_requests") or [])
		if open_request:
			self.revision_status = _("Revision requested")
		elif touched:
			self.revision_status = _("Design Rev. {0} changed line(s) {1}; party has not asked for a revision").format(
				cint(project.design_revision), ", ".join(touched))
		else:
			self.revision_status = _("Current")

	def set_follow_up(self):
		if self.follow_ups:
			last = sorted(self.follow_ups, key=lambda r: (getdate(r.follow_up_date), r.idx))[-1]
			if last.next_follow_up_date:
				self.next_follow_up_date = last.next_follow_up_date

	def set_offer_values(self):
		from entraco_crm.utils.currency import BASE_CURRENCY, get_rate

		if not self.currency or self.currency == BASE_CURRENCY:
			self.conversion_rate = 1
		elif not self.quotation and (not flt(self.conversion_rate) or flt(self.conversion_rate) == 1):
			# until a quotation fixes it, a foreign-currency enquiry is valued at today's rate
			self.conversion_rate = get_rate(self.currency) or 1
		self.offer_value_inr = flt(self.offer_value) * flt(self.conversion_rate)
		set_exchange_values(self)

	def set_day_counts(self):
		self.days_for_clearance = (
			date_diff(self.cleared_on, self.forwarded_on or self.enquiry_date) if self.cleared_on else 0
		)
		self.days_for_submission = (
			date_diff(self.offer_submission_date, self.cleared_on or self.enquiry_date) if self.offer_submission_date else 0
		)

	def check_duplicate(self):
		mode = crm_settings().duplicate_check or "Warn"
		if mode == "Off" or not self.busduct_project or self.status in CLOSED_STATUSES:
			return
		filters = {
			"busduct_project": self.busduct_project,
			"name": ("!=", self.name or ""),
			"status": ("not in", ("Lost", "Cancelled", "Regretted")),
		}
		party = {"customer": self.customer} if self.customer else {"customer_name": self.customer_name}
		dupes = frappe.get_all("Busduct Enquiry", filters={**filters, **party}, pluck="name")
		if not dupes:
			return
		msg = _("{0} has already enquired for project {1}: {2}").format(
			frappe.bold(self.customer_name), frappe.bold(self.project_name or self.busduct_project), ", ".join(dupes)
		)
		if mode == "Block" and self.is_new():
			frappe.throw(msg + "<br>" + _("Update the existing enquiry instead (use Enquiry Type 'Revision / Re-enquiry' there)."),
				title=_("Duplicate Enquiry"))
		elif self.is_new():
			frappe.msgprint(msg, title=_("Possible Duplicate"), indicator="orange", alert=False)

	def set_status(self):
		self.status = compute_status(self)

	# ------------------------------------------------------------------ actions
	@frappe.whitelist()
	def forward_for_clearance(self, user=None, note=None, required_by=None):
		"""Raise a Technical Clearance design input task to the design engineer (who gets it as an assignment)."""
		from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import make_design_task, open_tasks

		frappe.only_for(("Sales User", "Sales Manager", "System Manager"))
		user = user or self.forward_to or crm_settings().default_clearance_user
		if not user:
			frappe.throw(_("Select the design engineer to forward to"))
		self.forward_to = user
		self.forwarded_on = nowdate()
		self.cleared_on = None
		self.save()
		if not open_tasks(self.name, "Technical Clearance"):
			make_design_task(self.name, "Technical Clearance", user, required_by, note)
		return self.status

	@frappe.whitelist()
	def mark_cleared(self, remarks=None):
		from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import open_tasks

		frappe.only_for(("CRM Design Engineer", "Sales Manager", "System Manager"))
		self.cleared_on = nowdate()
		if not self.forward_to:
			self.forward_to = frappe.session.user
		if remarks:
			self.clearance_remarks = remarks
		self.save()
		for name in open_tasks(self.name, "Technical Clearance"):
			task = frappe.get_doc("Design Input Task", name)
			task.status, task.result = "Completed", "Cleared"
			task.design_remarks = task.design_remarks or remarks
			task.flags.ignore_permissions = True
			task.save()
		for todo in frappe.get_all("ToDo", filters={"reference_type": self.doctype, "reference_name": self.name, "status": "Open",
				"allocated_to": self.forward_to}, pluck="name"):
			frappe.db.set_value("ToDo", todo, "status", "Closed")
		return self.status

	@frappe.whitelist()
	def add_follow_up(self, discussion, mode="Call", next_follow_up_date=None, follow_up_date=None):
		self.append("follow_ups", {
			"follow_up_date": follow_up_date or nowdate(),
			"mode": mode,
			"discussion": discussion,
			"next_follow_up_date": next_follow_up_date,
			"followed_up_by": frappe.session.user,
		})
		self.save()
		return self.next_follow_up_date

	@frappe.whitelist()
	def mark_lost(self, lost_reason, competitor=None, competitor_price=None, remarks=None):
		if self.sales_order:
			frappe.throw(_("An order has been received against this enquiry"))
		self.is_lost = 1
		self.lost_date = nowdate()
		self.lost_reason = lost_reason
		self.lost_to_competitor = competitor
		self.competitor_price = flt(competitor_price)
		self.lost_remarks = remarks
		self.actual_finalisation_date = nowdate()
		self.save()
		self._declare_quotations_lost(lost_reason, competitor, remarks)
		return self.status

	@frappe.whitelist()
	def reopen(self):
		frappe.only_for(("Sales Manager", "System Manager"))
		self.is_lost = 0
		for f in ("lost_date", "lost_reason", "lost_to_competitor", "lost_remarks", "actual_finalisation_date"):
			self.set(f, None)
		self.competitor_price = 0
		self.hold_status = None
		self.save()
		return self.status

	@frappe.whitelist()
	def log_revision_request(self, reason="Design Change", description=None, requested_by=None, update_from_boq=1):
		"""The party has asked for a revised offer. Only this enquiry moves to the project's current design revision;
		the other parties stay on the revision they were quoted."""
		if self.status in CLOSED_STATUSES:
			frappe.throw(_("Enquiry {0} is {1}").format(self.name, self.status))
		project = frappe.get_doc("Busduct Project", self.busduct_project) if self.busduct_project else None
		project_rev = cint(project.design_revision) if project else 0
		updated = []
		if cint(update_from_boq) and project and project.boq_items:
			updated = self.update_lines_from_boq(project)
			self.design_revision = project_rev
		self.append("revision_requests", {
			"request_date": nowdate(), "reason": reason, "description": description, "requested_by": requested_by,
			"design_revision": project_rev, "status": "Open", "lines_updated": "\n".join(updated) or None,
		})
		if self.enquiry_type != "Revision / Re-enquiry":
			self.enquiry_type = "Revision / Re-enquiry"
		self.save()
		return {"updated": updated, "design_revision": project_rev}

	def update_lines_from_boq(self, project):
		boq = {r.name: r for r in project.boq_items}
		changes, keep = [], []
		for row in self.items:
			line = boq.get(row.project_boq_row) if row.project_boq_row else None
			if row.project_boq_row and (not line or line.line_status == "Deleted"):
				changes.append(_("{0}: removed (deleted from the project BOQ)").format(row.boq_ref))
				continue
			if line:
				diff = []
				for f in ("product_type", "rating_amp", "conductor", "voltage", "ip_rating", "configuration", "quantity", "uom",
						"item_code", "metal_kg_per_unit", "bom", "description"):
					new, old = line.get(f), row.get(f)
					if (new or None) != (old or None) and not (isinstance(new, (int, float)) and flt(new) == flt(old)):
						diff.append(f"{frappe.unscrub(f)} {old or '-'} > {new or '-'}")
						row.set(f, new)
				row.boq_revision = cint(line.changed_in_rev)
				if diff:
					changes.append(f"{row.boq_ref}: " + "; ".join(diff))
			keep.append(row)
		self.items = keep
		for i, row in enumerate(self.items, 1):
			row.idx = i
		return changes

	def _declare_quotations_lost(self, lost_reason, competitor, remarks):
		for name in frappe.get_all("Quotation", filters={"busduct_enquiry": self.name, "docstatus": 1,
				"status": ("in", ("Open", "Replied", "Partially Ordered"))}, pluck="name"):
			q = frappe.get_doc("Quotation", name)
			if q.status == "Partially Ordered":
				continue
			try:
				q.declare_enquiry_lost(
					[{"lost_reason": lost_reason}],
					[{"competitor": competitor}] if competitor else [],
					remarks or lost_reason,
				)
			except Exception:
				frappe.log_error(title=f"Entraco CRM: could not mark quotation {name} lost")


def set_exchange_values(doc, on_date=None):
	"""Exchange gain / loss of a foreign-currency offer: quote to order (fixed at order) and, at today's rate, on the
	order (or on the open offer before it is ordered). Base INR offers have none."""
	from entraco_crm.utils.currency import BASE_CURRENCY, rate_with_date

	fields = ("fx_gain_loss_order", "current_exchange_rate", "value_inr_today", "fx_gain_loss_today")
	if not doc.currency or doc.currency == BASE_CURRENCY:
		for f in fields:
			doc.set(f, 0)
		doc.current_rate_date = None
		return
	quote_rate = flt(doc.conversion_rate) or 1
	if doc.sales_order and flt(doc.order_exchange_rate):
		doc.fx_gain_loss_order = flt(doc.order_value_fc) * (flt(doc.order_exchange_rate) - quote_rate)
	else:
		doc.fx_gain_loss_order = 0
	today, rate_date = rate_with_date(doc.currency, on_date)
	doc.current_exchange_rate, doc.current_rate_date = today, rate_date if today else None
	if doc.sales_order and flt(doc.order_value_fc):
		amount, ref_rate = flt(doc.order_value_fc), flt(doc.order_exchange_rate) or quote_rate
	elif doc.status in CLOSED_STATUSES:
		amount, ref_rate = 0, quote_rate
	else:
		amount, ref_rate = flt(doc.offer_value), quote_rate
	doc.value_inr_today = amount * today if today else 0
	doc.fx_gain_loss_today = amount * (today - ref_rate) if today and amount else 0


@frappe.whitelist()
def refresh_exchange_rates():
	"""Daily: re-value open foreign-currency offers and orders at the latest exchange rate."""
	for name in frappe.get_all("Busduct Enquiry", filters={"currency": ("not in", ("INR", "")),
			"status": ("not in", ("Lost", "Cancelled", "Regretted"))}, pluck="name"):
		doc = frappe.get_doc("Busduct Enquiry", name)
		set_exchange_values(doc)
		doc.db_update()


def compute_status(doc):
	if doc.sales_order and frappe.db.get_value("Sales Order", doc.sales_order, "docstatus") == 1:
		return "Order Received"
	if cint(doc.is_lost):
		return "Lost"
	if doc.hold_status:
		return doc.hold_status
	if cint(doc.po_received):
		return "PO Received"
	if doc.quotation:
		return "Quoted"
	if doc.cleared_on:
		return "Technically Cleared"
	if doc.forwarded_on:
		return "Under Technical Clearance"
	return "Open"


def refresh_enquiry(name):
	"""Recompute the derived fields of an enquiry after a linked document changed."""
	doc = frappe.get_doc("Busduct Enquiry", name)
	doc.flags.ignore_permissions = True
	doc.flags.ignore_mandatory = True
	doc.flags.ignore_links = True
	doc.save()
	return doc


@frappe.whitelist()
def get_project_enquiries(busduct_project, exclude=None):
	if not busduct_project:
		return []
	frappe.has_permission("Busduct Project", doc=busduct_project, throw=True)
	filters = {"busduct_project": busduct_project}
	if exclude:
		filters["name"] = ("!=", exclude)
	return frappe.get_all(
		"Busduct Enquiry",
		filters=filters,
		fields=["name", "enquiry_date", "party_type", "customer_name", "status", "offer_value_inr", "quotation",
			"sales_office", "enquiry_owner", "sales_order", "quotation_revision", "boq_coverage", "boq_lines_covered",
			"design_revision", "revision_status"],
		order_by="enquiry_date desc, name desc",
		limit=50,
	)


