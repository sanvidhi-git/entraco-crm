# Copyright (c) 2026, Sanvidhi Tech Pvt. Ltd. and contributors
# For license information, please see license.txt
"""Order Acknowledgement — format F-SALES-06 (Internal Order Acknowledgement).

Made when the customer's PO arrives against a quoted enquiry. It records the job number, PO, delivery
and the three contact sets (drawing submission, technical, site), and carries the contract review of
ISO 9001 clause 8.2.3: the four review points must be ticked before a Sales Manager approves (submits) it.
The sales order is then made from the approved acknowledgement."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

REVIEW_POINTS = ("technical_review", "commercial_review", "payment_terms_review", "delivery_review")


class OrderAcknowledgement(Document):
	def validate(self):
		self.validate_quotation()
		self.set_revision()
		if not self.items:
			self.set_items_from_quotation()

	def before_insert(self):
		if self.job_no and frappe.db.exists("Order Acknowledgement", {"job_no": self.job_no, "docstatus": ("<", 2)}):
			frappe.throw(_("Job No. {0} is already used").format(self.job_no))

	def after_insert(self):
		if not self.job_no:
			self.db_set("job_no", self.name)

	def validate_quotation(self):
		q = frappe.db.get_value("Quotation", self.quotation, ["docstatus", "busduct_enquiry", "party_name", "quotation_to"],
			as_dict=True)
		if not q or q.docstatus != 1:
			frappe.throw(_("Quotation {0} must be submitted").format(self.quotation))
		if q.busduct_enquiry and q.busduct_enquiry != self.busduct_enquiry:
			frappe.throw(_("Quotation {0} belongs to enquiry {1}").format(self.quotation, q.busduct_enquiry))
		if q.quotation_to == "Customer" and q.party_name != self.customer:
			frappe.throw(_("Customer does not match quotation {0}").format(self.quotation))

	def set_revision(self):
		if self.amended_from:
			self.revision = cint(frappe.db.get_value("Order Acknowledgement", self.amended_from, "revision")) + 1
			if not self.job_no:
				self.job_no = frappe.db.get_value("Order Acknowledgement", self.amended_from, "job_no")

	def set_items_from_quotation(self):
		for row in frappe.get_all("Quotation Item", filters={"parent": self.quotation},
				fields=["busduct_type", "item_code", "description", "qty", "uom"], order_by="idx"):
			self.append("items", {"busduct_type": row.busduct_type, "item_code": row.item_code, "description": row.description,
				"qty": row.qty, "uom": row.uom})

	def before_submit(self):
		missing = [self.meta.get_label(f) for f in REVIEW_POINTS if not cint(self.get(f))]
		if missing:
			frappe.throw(_("Complete the order review before approval:") + "<br>• " + "<br>• ".join(missing),
				title=_("Order Review Pending"))
		self.approved_by = frappe.session.user
		self.approved_on = now_datetime()

	def on_submit(self):
		self.update_enquiry()

	def on_cancel(self):
		if self.sales_order and frappe.db.get_value("Sales Order", self.sales_order, "docstatus") == 1:
			frappe.throw(_("Cancel sales order {0} first").format(self.sales_order))
		self.update_enquiry(cancel=True)

	def update_enquiry(self, cancel=False):
		from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_enquiry

		enquiry = frappe.get_doc("Busduct Enquiry", self.busduct_enquiry)
		if cancel:
			if enquiry.order_acknowledgement != self.name:
				return
			other = frappe.get_all("Order Acknowledgement", filters={"busduct_enquiry": self.busduct_enquiry, "docstatus": 1,
				"name": ("!=", self.name)}, fields=["name", "po_no", "po_date"], order_by="creation desc", limit=1)
			values = (
				{"order_acknowledgement": other[0].name, "po_no": other[0].po_no, "po_date": other[0].po_date, "po_received": 1}
				if other else {"order_acknowledgement": None, "po_no": None, "po_date": None, "po_received": 0}
			)
		else:
			values = {"order_acknowledgement": self.name, "po_no": self.po_no, "po_date": self.po_date, "po_received": 1}
		frappe.db.set_value("Busduct Enquiry", enquiry.name, values)
		refresh_enquiry(enquiry.name)
