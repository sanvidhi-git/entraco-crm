"""PO received -> Order Acknowledgement (F-SALES-06) -> Sales Order."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from entraco_crm.entraco_crm.index_pricing import PV_FIELDS, copy_basis_to_order
from entraco_crm.utils.settings import crm_settings


@frappe.whitelist()
def make_order_acknowledgement(enquiry, po_no=None, po_date=None, delivery_date=None, po_value=None):
	enq = frappe.get_doc("Busduct Enquiry", enquiry)
	enq.check_permission("read")
	frappe.has_permission("Order Acknowledgement", "create", throw=True)
	if not enq.quotation:
		frappe.throw(_("Submit a quotation for enquiry {0} first").format(enq.name), title=_("No Quotation"))
	q = frappe.get_doc("Quotation", enq.quotation)
	if q.docstatus != 1:
		frappe.throw(_("Quotation {0} is not submitted").format(q.name))

	oa = frappe.get_doc({
		"doctype": "Order Acknowledgement",
		"busduct_enquiry": enq.name,
		"quotation": q.name,
		"customer": q.party_name,
		"po_no": po_no or enq.customer_reference,
		"po_date": po_date or nowdate(),
		"po_value": po_value or q.net_total,
		"delivery_date": delivery_date or q.valid_till or nowdate(),
		"delivery_address": (q.shipping_address or q.address_display or enq.address or "").replace("<br>", "\n"),
		"technical_contact_person": enq.contact_person,
		"technical_email": enq.email_id,
		"technical_phone": enq.mobile_no,
		"drawing_contact_person": enq.contact_person,
		"drawing_email": enq.email_id,
		"drawing_phone": enq.mobile_no,
		"payment_terms": q.payment_terms_template or None,
		"price_basis": q.get("price_basis") or "Firm",
		"metal_rate_date": q.get("metal_rate_date"),
		"material_basis": [{k: b.get(k) for k in ("material", "rate", "rate_date", "source", "index_rate", "total_qty", "value")}
			for b in q.get("material_basis") or []],
		**{f: q.get(f) for f in PV_FIELDS},
		"pv_components": [{k: c.get(k) for k in ("price_index", "weight_pct", "base_date", "base_value", "index_rate")}
			for c in q.get("pv_components") or []],
	})
	oa.flags.ignore_mandatory = not (oa.po_no and oa.delivery_date)
	oa.insert()
	return oa.name


@frappe.whitelist()
def make_sales_order(order_acknowledgement):
	from erpnext.selling.doctype.quotation.quotation import make_sales_order as quotation_to_order

	oa = frappe.get_doc("Order Acknowledgement", order_acknowledgement)
	oa.check_permission("read")
	frappe.has_permission("Sales Order", "create", throw=True)
	if oa.docstatus != 1:
		frappe.throw(_("Approve (submit) the order acknowledgement first"))
	existing = frappe.db.get_value("Sales Order", {"order_acknowledgement": oa.name, "docstatus": ("<", 2)})
	if existing:
		return existing

	so = quotation_to_order(oa.quotation)
	delivery = getdate(oa.delivery_date) if oa.delivery_date else None
	if delivery and delivery < getdate(so.transaction_date):
		delivery = getdate(so.transaction_date)
	so.update({
		"po_no": oa.po_no,
		"po_date": oa.po_date,
		"delivery_date": delivery,
		"busduct_enquiry": oa.busduct_enquiry,
		"busduct_project": oa.busduct_project,
		"order_acknowledgement": oa.name,
		"job_no": oa.job_no,
	})
	# the basis agreed in the order review is locked on the order (BRD SAL-09)
	if oa.price_basis:
		so.price_basis = oa.price_basis
	copy_basis_to_order(so, oa)
	for row in so.items:
		row.delivery_date = delivery
	so.insert()
	oa.db_set("sales_order", so.name)
	return so.name


# ------------------------------------------------------------------ hooks on standard selling documents
def quotation_validate(doc, method=None):
	if not doc.get("busduct_enquiry"):
		return
	enq = frappe.db.get_value("Busduct Enquiry", doc.busduct_enquiry, ["busduct_project", "status"], as_dict=True)
	if not enq:
		return
	doc.busduct_project = enq.busduct_project
	if doc.amended_from:
		# a cancel-and-amend revision: amended_from already points at the (cancelled) earlier offer
		doc.quotation_revision = cint(frappe.db.get_value("Quotation", doc.amended_from, "quotation_revision")) + 1
	elif doc.previous_quotation:
		doc.quotation_revision = cint(frappe.db.get_value("Quotation", doc.previous_quotation, "quotation_revision")) + 1
	elif doc.is_new() and not doc.quotation_revision:
		doc.quotation_revision = 0
	if doc.is_new() and not doc.design_revision:
		doc.design_revision = cint(frappe.db.get_value("Busduct Enquiry", doc.busduct_enquiry, "design_revision"))


def quotation_changed(doc, method=None):
	if not doc.get("busduct_enquiry"):
		return
	if method == "on_submit" and (doc.get("previous_quotation") or doc.amended_from):
		close_revision_requests(doc)
	sync_offer(doc.busduct_enquiry)


def close_revision_requests(quotation):
	"""A revised offer has gone out: the party's open revision requests are answered by it."""
	for name in frappe.get_all("Enquiry Revision Request", filters={"parent": quotation.busduct_enquiry,
			"parenttype": "Busduct Enquiry", "status": "Open"}, pluck="name"):
		frappe.db.set_value("Enquiry Revision Request", name, {"status": "Offer Revised",
			"revised_quotation": quotation.name, "quotation_revision": quotation.quotation_revision})


def sync_offer(enquiry):
	"""Point the enquiry at its latest submitted quotation and carry the offer value across."""
	from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_enquiry

	latest = frappe.get_all("Quotation", filters={"busduct_enquiry": enquiry, "docstatus": 1},
		fields=["name", "quotation_revision", "net_total", "currency", "conversion_rate", "transaction_date"],
		order_by="quotation_revision desc, creation desc", limit=1)
	current = frappe.db.get_value("Busduct Enquiry", enquiry, "offer_submission_date")
	if latest:
		q = latest[0]
		values = {"quotation": q.name, "quotation_revision": q.quotation_revision, "offer_value": q.net_total,
			"currency": q.currency, "conversion_rate": q.conversion_rate or 1,
			"offer_submission_date": current or q.transaction_date, "quote_rate_date": q.transaction_date}
	else:
		values = {"quotation": None, "quotation_revision": 0, "offer_value": 0}
	frappe.db.set_value("Busduct Enquiry", enquiry, values)
	refresh_enquiry(enquiry)


def sales_order_validate(doc, method=None):
	if not doc.get("busduct_enquiry"):
		quotations = {r.prevdoc_docname for r in doc.items if r.get("prevdoc_docname")}
		for q in quotations:
			enquiry = frappe.db.get_value("Quotation", q, "busduct_enquiry")
			if enquiry:
				doc.busduct_enquiry = enquiry
				break
	if doc.get("busduct_enquiry"):
		doc.busduct_project = frappe.db.get_value("Busduct Enquiry", doc.busduct_enquiry, "busduct_project")
		if not doc.get("order_acknowledgement"):
			quotations = [r.prevdoc_docname for r in doc.items if r.get("prevdoc_docname")]
			oa = frappe.get_all("Order Acknowledgement", filters={"busduct_enquiry": doc.busduct_enquiry, "docstatus": 1,
				**({"quotation": ("in", quotations)} if quotations else {})}, fields=["name", "job_no"],
				order_by="creation desc", limit=1)
			if oa:
				doc.order_acknowledgement, doc.job_no = oa[0].name, oa[0].job_no
	if doc.docstatus == 0 and doc.get("order_acknowledgement") and (doc.is_new() or not doc.get("material_basis")):
		oa = frappe.get_doc("Order Acknowledgement", doc.order_acknowledgement)
		if oa.get("material_basis") or oa.get("pv_formula"):
			doc.price_basis = oa.price_basis or doc.price_basis
			copy_basis_to_order(doc, oa)


def sales_order_before_submit(doc, method=None):
	if doc.get("busduct_enquiry") and cint(crm_settings().require_order_acknowledgement) and not doc.get("order_acknowledgement"):
		frappe.throw(_("Approve an Order Acknowledgement for enquiry {0} before submitting the sales order").format(
			doc.busduct_enquiry), title=_("Order Acknowledgement Required"))
	if doc.get("order_acknowledgement") and frappe.db.get_value("Order Acknowledgement", doc.order_acknowledgement, "docstatus") != 1:
		frappe.throw(_("Order Acknowledgement {0} is not approved").format(doc.order_acknowledgement))


def sales_order_on_submit(doc, method=None):
	from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_enquiry

	if doc.get("order_acknowledgement"):
		frappe.db.set_value("Order Acknowledgement", doc.order_acknowledgement, "sales_order", doc.name)
	if not doc.get("busduct_enquiry"):
		return
	values = {"sales_order": doc.name, "order_value": doc.base_net_total, "actual_finalisation_date": doc.transaction_date,
		"po_received": 1, "is_lost": 0, "order_value_fc": doc.net_total, "order_exchange_rate": flt(doc.conversion_rate) or 1}
	enq = frappe.db.get_value("Busduct Enquiry", doc.busduct_enquiry, ["po_no", "po_date"], as_dict=True)
	if not enq.po_no:
		values.update(po_no=doc.po_no, po_date=doc.po_date)
	frappe.db.set_value("Busduct Enquiry", doc.busduct_enquiry, values)
	refresh_enquiry(doc.busduct_enquiry)


def sales_order_on_cancel(doc, method=None):
	from entraco_crm.enquiry_management.doctype.busduct_enquiry.busduct_enquiry import refresh_enquiry

	if doc.get("order_acknowledgement") and frappe.db.get_value("Order Acknowledgement", doc.order_acknowledgement,
			"sales_order") == doc.name:
		frappe.db.set_value("Order Acknowledgement", doc.order_acknowledgement, "sales_order", None)
	if doc.get("busduct_enquiry") and frappe.db.get_value("Busduct Enquiry", doc.busduct_enquiry, "sales_order") == doc.name:
		frappe.db.set_value("Busduct Enquiry", doc.busduct_enquiry,
			{"sales_order": None, "order_value": 0, "actual_finalisation_date": None, "order_value_fc": 0, "order_exchange_rate": 0})
		refresh_enquiry(doc.busduct_enquiry)
