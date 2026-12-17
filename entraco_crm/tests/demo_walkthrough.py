"""Demo data for training and screenshots: one client project, two enquiries (a contractor on an IEEMA PV clause and
an OEM that is lost), clearance, data sheet, an index-linked quotation, order acknowledgement, sales order and a
part dispatch. Run on a TEST site after the scenario (it needs the scenario's users, settings and index rates):

    bench --site <test-site> execute entraco_crm.tests.demo_walkthrough.run
"""

import frappe
from frappe.utils import add_days, nowdate

from entraco_crm.tests.scenario_enquiry_to_order import DESIGN_USER, SALES_MANAGER, SALES_USER, _review_and_submit


def as_user(user):
	frappe.set_user(user)


def run():
	out = {}
	company = frappe.get_all("Company", pluck="name")[0]
	as_user(SALES_USER)
	consultant = frappe.db.get_value("Consultant", {"consultant_name": "Spectrum MEP Consultants"}) or frappe.get_doc(
		{"doctype": "Consultant", "consultant_name": "Spectrum MEP Consultants", "city": "Mumbai", "entraco_make_approved": 1}).insert().name
	project = frappe.get_doc({"doctype": "Busduct Project", "project_name": "Skyline Data Centre Phase 2", "end_client": "Skyline Digital Infra Pvt Ltd",
		"location": "Navi Mumbai", "sector": "Data Centre", "consultant": consultant, "make_approval_status": "Make Approved",
		"company": company}).insert()
	out["project"] = project.name

	def enquiry(party, party_type, items, **kw):
		return frappe.get_doc({"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad",
			"busduct_project": project.name, "party_type": party_type, "customer_name": party, "contact_person": "Anil Deshmukh",
			"mobile_no": "9820012345", "email_id": f"anil@{party.split()[0].lower()}.example.com", "address": "Unit 4, TTC MIDC\nMahape",
			"city": "Navi Mumbai", "items": items, "expected_finalisation_date": add_days(nowdate(), 40), **kw}).insert()

	e1 = enquiry("Orion Electricals EPC", "EPC / MEP Contractor", [
		{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "voltage": "LV (415 V)", "ip_rating": "IP55",
			"configuration": "3P+N+E", "quantity": 160, "uom": "Mtr", "estimated_rate": 54000, "metal_kg_per_unit": 38,
			"conversion_value_per_unit": 18000},
		{"product_type": "Tap-off Box", "rating_amp": 400, "quantity": 16, "uom": "Nos", "estimated_rate": 38000},
		{"product_type": "Resin Cast Busduct", "rating_amp": 2500, "conductor": "Aluminium", "ip_rating": "IP68", "quantity": 40,
			"uom": "Mtr", "metal_kg_per_unit": 14, "conversion_value_per_unit": 16000},
	])
	e2 = enquiry("Vertex Panels", "OEM / Panel Builder", [
		{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "quantity": 150, "uom": "Mtr"},
	])
	out.update(e1=e1.name, e2=e2.name)
	e1.forward_for_clearance(DESIGN_USER, "Check 4000 A rating, route via riser shaft")
	as_user(DESIGN_USER)
	frappe.get_doc("Busduct Enquiry", e1.name).mark_cleared("Cleared: 4000 A Cu sandwich, IP55, horizontal + riser")
	from entraco_crm.enquiry_management.api import create_customer, make_data_sheet, make_quotation

	out["data_sheet"] = make_data_sheet(e1.name)
	as_user(SALES_USER)
	customer = create_customer(e1.name)
	as_user(SALES_MANAGER)
	c = frappe.get_doc("Customer", customer)
	c.pv_formula = "IEEMA - Copper Busduct"
	c.save()
	as_user(SALES_USER)
	q = frappe.get_doc("Quotation", make_quotation(e1.name))
	q.submit()
	out["quotation"] = q.name
	frappe.get_doc("Busduct Enquiry", e1.name).add_follow_up("Client reviewing offer; site visit planned", "Visit", add_days(nowdate(), 3))
	competitor = frappe.db.get_value("Competitor", {"competitor_name": "Rival Busways"}) or frappe.get_doc(
		{"doctype": "Competitor", "competitor_name": "Rival Busways"}).insert(ignore_permissions=True).name
	frappe.get_doc("Busduct Enquiry", e2.name).mark_lost("Price Higher than Competitor", competitor, 7800000, "L1 by 5%")

	from entraco_crm.order_booking.api import make_order_acknowledgement, make_sales_order

	oa = make_order_acknowledgement(e1.name, "ORN/PO/2026/118", nowdate(), add_days(nowdate(), 75))
	out["oa"] = oa
	as_user(SALES_MANAGER)
	_review_and_submit(oa)
	so = frappe.get_doc("Sales Order", make_sales_order(oa))
	so.submit()
	out["sales_order"] = so.name
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	frappe.set_user("Administrator")
	dn = make_delivery_note(so.name)
	dn.items = [r for r in dn.items if r.so_detail == so.items[0].name]
	dn.items[0].qty = 60
	dn.insert()
	dn.submit()
	out["delivery_note"] = dn.name
	frappe.db.commit()
	return out
