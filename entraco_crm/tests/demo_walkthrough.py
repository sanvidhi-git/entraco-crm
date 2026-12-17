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
	from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import make_design_task

	as_user(SALES_USER)
	out["ga_task"] = make_design_task(e1.name, "GA / Layout Drawing", DESIGN_USER, add_days(nowdate(), 2),
		"GA and riser layout for blocks A and B; tap-off positions as per SLD", "High")
	out["survey_task"] = make_design_task(e1.name, "Route Survey / Site Measurement", DESIGN_USER, add_days(nowdate(), 5),
		"Site measurement of the riser shaft")
	as_user(DESIGN_USER)
	t = frappe.get_doc("Design Input Task", out["survey_task"])
	t.status = "Awaiting Client Input"
	t.design_remarks = "Shaft drawings awaited from the client"
	t.save()
	as_user(DESIGN_USER)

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
	from entraco_crm.messaging import get_message, send

	m = get_message("Quotation", q.name)
	send("Quotation", q.name, whatsapp=1, mobile=m["mobile"], message=m["message"], template=m["template"])
	q2 = frappe.get_doc("Quotation", make_quotation(e1.name))
	q2.apply_discount_on, q2.additional_discount_percentage = "Net Total", 8
	q2.entraco_subject = "Alternative offer with 8% special discount"
	q2.save()
	out["discount_quotation"] = q2.name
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
	# purchase of raw materials mapped to the index (purchase-side variance)
	supplier = frappe.db.get_value("Supplier", {"supplier_name": "Hindalco Copper Test"}) or frappe.get_doc({"doctype": "Supplier",
		"supplier_name": "Hindalco Copper Test", "supplier_group": frappe.get_all("Supplier Group", filters={"is_group": 0},
		pluck="name")[0]}).insert().name
	group = frappe.get_all("Item Group", filters={"is_group": 0}, pluck="name")[0]
	for code, name, index in (("RM-CU-STRIP-100x10", "Copper strip 100 x 10 mm", "Copper"),
			("RM-CRCA-1.6", "CRCA sheet 1.6 mm", "Steel - CRCA Sheet"), ("RM-EPOXY-PC", "Epoxy powder", "Epoxy Powder Coating")):
		if not frappe.db.exists("Item", code):
			frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": group, "stock_uom": "Kg",
				"is_stock_item": 1, "purchase_price_index": index, "index_uom_factor": 1}).insert()
	rates = {i: frappe.db.get_value("Price Index Rate", {"material": i}, "rate", order_by="rate_date desc, creation desc") or 0
		for i in ("Copper", "Steel - CRCA Sheet", "Epoxy Powder Coating")}
	po = frappe.get_doc({"doctype": "Purchase Order", "supplier": supplier, "company": company, "transaction_date": nowdate(),
		"schedule_date": add_days(nowdate(), 10), "items": [
			{"item_code": "RM-CU-STRIP-100x10", "qty": 2500, "rate": round(rates["Copper"] * 1.042), "schedule_date": add_days(nowdate(), 10)},
			{"item_code": "RM-CRCA-1.6", "qty": 1200, "rate": round(rates["Steel - CRCA Sheet"] * 0.98, 2), "schedule_date": add_days(nowdate(), 10)},
			{"item_code": "RM-EPOXY-PC", "qty": 150, "rate": round(rates["Epoxy Powder Coating"] * 1.01, 2), "schedule_date": add_days(nowdate(), 10)},
		]})
	po.insert()
	po.submit()
	out["purchase_order"] = po.name
	frappe.db.commit()
	return out
