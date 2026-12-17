"""Discount approval limits (BRD SAL-08): each role may give a quotation discount up to its limit in Entraco CRM
Settings; a higher discount needs approval by a user whose role allows it, before the quotation is submitted.

Discount on a line = (list price - rate) / list price, where the list price is the price list rate or, on an
index-linked line, the index-derived price. The quotation's discount is the highest line discount or the overall
discount (lines plus any additional discount), whichever is higher. An approval holds for the discount approved;
a higher discount needs a fresh approval."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from entraco_crm.utils.settings import crm_settings


def limits():
	return {r.role: flt(r.max_discount_pct) for r in (crm_settings().get("discount_limits") or []) if r.role}


def user_limit(user=None):
	table = limits()
	roles = set(frappe.get_roles(user or frappe.session.user))
	allowed = [pct for role, pct in table.items() if role in roles]
	return max(allowed) if allowed else 0.0


def quotation_discount(doc):
	gross, line_max = 0.0, 0.0
	for row in doc.items:
		plr = flt(row.price_list_rate)
		if plr > 0:
			line_max = max(line_max, (plr - flt(row.rate)) / plr * 100)
			gross += plr * flt(row.qty)
		else:
			gross += flt(row.amount)
	overall = (gross - flt(doc.net_total)) / gross * 100 if gross > 0 else 0
	return round(max(line_max, overall, 0), 2)


def quotation_validate(doc, method=None):
	doc.max_discount_pct = quotation_discount(doc)
	table = limits()
	if not table:
		doc.discount_approval_required = 0
		return
	doc.discount_approval_required = 1 if doc.max_discount_pct > user_limit(doc.owner or frappe.session.user) + 0.005 else 0
	if doc.discount_approved_by and doc.max_discount_pct > flt(doc.discount_approved_pct) + 0.005:
		doc.discount_approved_by = None
		doc.discount_approved_pct = 0


def approvers_for(pct):
	return sorted(role for role, limit in limits().items() if limit + 0.005 >= pct)


def quotation_before_submit(doc, method=None):
	check_design_tasks(doc)
	if not limits():
		return
	pct = flt(doc.max_discount_pct)
	if pct <= user_limit() + 0.005:
		return
	if doc.discount_approved_by and flt(doc.discount_approved_pct) + 0.005 >= pct:
		return
	frappe.throw(_("Discount of {0}% is above your limit of {1}%. It needs approval by: {2}.").format(
		pct, user_limit(), ", ".join(approvers_for(pct)) or _("nobody (raise the limits in Entraco CRM Settings)")),
		title=_("Discount Approval Needed"))


@frappe.whitelist()
def approve_discount(quotation, remarks=None):
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft quotation can be approved"))
	pct = quotation_discount(doc)
	if pct > user_limit() + 0.005:
		frappe.throw(_("Your discount limit is {0}%; this quotation has {1}%. Approvers: {2}").format(
			user_limit(), pct, ", ".join(approvers_for(pct))), title=_("Not Permitted"))
	doc.discount_approved_by = frappe.session.user
	doc.discount_approved_pct = pct
	doc.discount_approval_remarks = remarks
	doc.add_comment("Comment", _("Discount of {0}% approved{1}").format(pct, f": {remarks}" if remarks else ""))
	doc.save()
	return {"approved_by": doc.discount_approved_by, "pct": pct}


@frappe.whitelist()
def get_my_discount_limit():
	return {"limit": user_limit(), "configured": bool(limits())}


def check_design_tasks(doc):
	if not doc.get("busduct_enquiry") or not cint(crm_settings().get("require_design_tasks_closed")):
		return
	from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import open_tasks

	pending = open_tasks(doc.busduct_enquiry)
	if pending:
		frappe.throw(_("Design input task(s) {0} for enquiry {1} are still open").format(", ".join(pending), doc.busduct_enquiry),
			title=_("Design Inputs Pending"))
