"""End-to-end scenario: one client project, enquiries from two contractors and an OEM, technical clearance,
data sheet, metal-linked quotation (dated copper rate + conversion value, floor price and stale-rate controls)
with a revision, follow-ups, a lost order, order acknowledgement with contract review and the copper basis,
sales order, a dispatch with its price variation, all registers, and the reversal of an order.

Run on a TEST site only (it creates users, customers, quotations and sales orders):

    bench --site <test-site> execute entraco_crm.tests.scenario_enquiry_to_order.run

On a fresh site with no company it first completes the setup wizard (India, INR).
"""

import time
import traceback

import frappe
from frappe.utils import add_days, cint, flt, nowdate

DESIGN_USER = "design.engineer@entraco.test"
SALES_USER = "sales.exec@entraco.test"
SALES_MANAGER = "sales.head@entraco.test"


def run():
	frappe.set_user("Administrator")
	ensure_company()
	TAG = str(int(time.time()))[-6:]
	RESULTS, X = [], frappe._dict()

	def check(name, fn, user="Administrator"):
		frappe.set_user(user)
		try:
			out = fn()
			RESULTS.append(("PASS", name, out if out is not None else ""))
			frappe.db.commit()
			return out
		except Exception as e:
			frappe.db.rollback()
			RESULTS.append(("FAIL", name, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"))
			return None
		finally:
			frappe.set_user("Administrator")

	def expect_error(name, fn, contains=None, user="Administrator"):
		frappe.set_user(user)
		try:
			fn()
		except Exception as e:
			frappe.db.rollback()
			msg = str(e)
			if isinstance(e, (KeyError, AttributeError, NameError, TypeError, IndexError)):
				RESULTS.append(("FAIL", name, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-800:]}"))
			else:
				ok = not contains or contains.lower() in msg.lower()
				RESULTS.append(("PASS" if ok else "FAIL", name, f"blocked: {msg[:140]}" if ok else f"wrong message: {msg}"))
			frappe.clear_messages()
		else:
			frappe.db.rollback()
			RESULTS.append(("FAIL", name, "was not blocked"))
		finally:
			frappe.set_user("Administrator")

	def ok(cond, msg):
		if not cond:
			raise AssertionError(msg)

	company = frappe.get_all("Company", pluck="name")[0]

	# ---------------------------------------------------------------- 0. users and settings
	def setup():
		for email, roles in ((DESIGN_USER, ["CRM Design Engineer"]), (SALES_USER, ["Sales User"]),
				(SALES_MANAGER, ["Sales User", "Sales Manager"])):
			if not frappe.db.exists("User", email):
				u = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0})
				u.insert(ignore_permissions=True)
				u.add_roles(*roles)
		s = frappe.get_single("Entraco CRM Settings")
		s.default_company = company
		s.default_sales_office = "Ahmedabad"
		s.default_clearance_user = DESIGN_USER
		s.duplicate_check = "Warn"
		s.require_order_acknowledgement = 1
		s.save()
		return company

	check("0 users, roles and settings", setup)

	# ---------------------------------------------------------------- 1. project and enquiries
	def project():
		c = frappe.get_doc({"doctype": "Consultant", "consultant_name": f"Spectral MEP {TAG}", "city": "Mumbai",
			"entraco_make_approved": 1}).insert()
		p = frappe.get_doc({"doctype": "Busduct Project", "project_name": f"Hyperscale DC Campus {TAG}", "end_client": "Navi DC Pvt Ltd",
			"location": "Navi Mumbai", "sector": "Data Centre", "consultant": c.name, "make_approval_status": "Make Approved",
			"company": company}).insert()
		X.project, X.consultant = p.name, c.name
		return p.name

	check("1.1 client project registered", project, SALES_USER)

	def enquiry(party, party_type, items, **kw):
		d = frappe.get_doc({
			"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad", "busduct_project": X.project,
			"party_type": party_type, "customer_name": party, "contact_person": "Rahul Mehta", "mobile_no": "9800000000",
			"email_id": f"rahul.{TAG}@example.com", "address": "Plot 12, MIDC\nAndheri East", "city": "Mumbai",
			"items": items, **kw,
		})
		d.insert()
		return d

	def first_enquiry():
		d = enquiry(f"Voltline EPC {TAG}", "EPC / MEP Contractor", [
			{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "voltage": "LV (415 V)",
				"ip_rating": "IP55", "configuration": "3P+N+E", "quantity": 120, "uom": "Mtr", "estimated_rate": 52000,
				"metal_kg_per_unit": 38, "conversion_value_per_unit": 18000},
			{"product_type": "Tap-off Box", "rating_amp": 400, "quantity": 12, "uom": "Nos", "estimated_rate": 38000},
		], mep_contractor="", expected_finalisation_date=add_days(nowdate(), 45))
		X.e1 = d.name
		ok(d.status == "Open", d.status)
		ok(d.consultant == X.consultant, "consultant fetched from project")
		ok(flt(d.total_qty_mtr) == 120, d.total_qty_mtr)
		ok(d.rating_summary == "4000A, 400A", d.rating_summary)
		ok(cint(d.sandwich_busduct) and cint(d.other_products), "product flags")
		ok(str(d.submission_due_date) == str(add_days(d.enquiry_date, 7)), "default due date")
		ok(d.name.startswith("EBB-"), d.name)
		return f"{d.name} {d.status} {d.total_qty_mtr} m, est {d.estimated_value}"

	check("1.2 enquiry from contractor A (F-SALES-01 fields, scope totals, due date)", first_enquiry, SALES_USER)

	def second_enquiry():
		d = enquiry(f"PowerGrid Panels {TAG}", "OEM / Panel Builder", [
			{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "quantity": 110, "uom": "Mtr"},
		], mep_contractor=f"Voltline EPC {TAG}")
		X.e2 = d.name
		d.run_method("onload")
		related = d.get_onload().get("related")
		ok(any(r.name == X.e1 for r in related), "first enquiry listed on the second")
		return f"{d.name}; other enquiries on project: {[r.name for r in related]}"

	check("1.3 enquiry from an OEM for the same project sees the other enquiry", second_enquiry, SALES_USER)

	def duplicate_warn():
		d = enquiry(f"Voltline EPC {TAG}", "EPC / MEP Contractor", [{"product_type": "Busbars", "quantity": 5}])
		msgs = [m for m in frappe.message_log if "already enquired" in str(m)]
		ok(msgs, "duplicate warning shown")
		X.e3 = d.name
		return d.name

	check("1.4 duplicate enquirer on the same project is warned (mode Warn)", duplicate_warn, SALES_USER)
	frappe.db.set_single_value("Entraco CRM Settings", "duplicate_check", "Block")
	frappe.local.entraco_crm_settings = None
	frappe.db.commit()
	expect_error("1.5 duplicate is blocked (mode Block)", lambda: enquiry(f"Voltline EPC {TAG}", "EPC / MEP Contractor",
		[{"product_type": "Busbars", "quantity": 5}]), "already enquired", SALES_USER)
	frappe.db.set_single_value("Entraco CRM Settings", "duplicate_check", "Warn")
	frappe.local.entraco_crm_settings = None
	frappe.db.commit()

	# ---------------------------------------------------------------- 2. clearance and data sheet
	def forward():
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.forward_for_clearance(DESIGN_USER, "Check 4000A rating and route")
		d.reload()
		ok(d.status == "Under Technical Clearance", d.status)
		ok(frappe.db.exists("ToDo", {"reference_name": X.e1, "allocated_to": DESIGN_USER, "status": "Open"}), "ToDo for design")
		return d.status

	check("2.1 forwarded for technical clearance; design engineer gets a to-do", forward, SALES_USER)

	def cleared():
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.mark_cleared("Cleared, 4000A Cu sandwich OK")
		d.reload()
		ok(d.status == "Technically Cleared", d.status)
		ok(d.cleared_on and d.days_for_clearance == 0, d.days_for_clearance)
		return d.status

	check("2.2 design engineer marks it cleared", cleared, DESIGN_USER)

	def data_sheet():
		from entraco_crm.enquiry_management.api import make_data_sheet

		name = make_data_sheet(X.e1)
		ds = frappe.get_doc("Busduct Data Sheet", name)
		ok(ds.rating_amp == 4000 and ds.conductor == "Copper", "data sheet prefilled")
		ok(frappe.db.get_value("Busduct Enquiry", X.e1, "data_sheet") == name, "linked on enquiry")
		return f"{name}: {ds.subject}"

	check("2.3 data sheet (F-Sales-03) made from the enquiry", data_sheet, DESIGN_USER)

	# ---------------------------------------------------------------- 3. customer and quotation
	from entraco_crm.enquiry_management.api import create_customer, make_quotation

	expect_error("3.1 quotation needs a customer first", lambda: make_quotation(X.e1), "customer", SALES_USER)

	def customer():
		name = create_customer(X.e1)
		ok(frappe.db.get_value("Busduct Enquiry", X.e1, "customer") == name, "customer set on enquiry")
		ok(frappe.get_all("Dynamic Link", filters={"link_doctype": "Customer", "link_name": name, "parenttype": "Contact"}),
			"contact made")
		return name

	X.customer = check("3.2 customer, contact and address created from the enquirer", customer, SALES_USER)

	def metal_rates():
		for metal, rate, days, source in (("Copper", 850, -10, "MCX"), ("Copper", 900, 0, "MCX"), ("Aluminium", 250, 0, "MCX")):
			if not frappe.db.exists("Metal Rate", {"metal": metal, "rate_date": add_days(nowdate(), days), "source": source}):
				frappe.get_doc({"doctype": "Metal Rate", "metal": metal, "rate_date": add_days(nowdate(), days), "rate": rate,
					"source": source}).insert()
			else:
				frappe.db.set_value("Metal Rate", {"metal": metal, "rate_date": add_days(nowdate(), days), "source": source}, "rate", rate)
		frappe.db.delete("Metal Rate", {"rate_date": nowdate(), "source": "LME"})
		from entraco_crm.entraco_crm.metal_pricing import get_metal_rate

		ok(flt(get_metal_rate("Copper").rate) == 900, "latest copper rate")
		ok(flt(get_metal_rate("Copper", add_days(nowdate(), -5)).rate) == 850, "copper rate as on an earlier date")
		return "Cu 850 (10 days ago), Cu 900 and Al 250 (today)"

	check("3.3a metal rate master: dated copper / aluminium rates", metal_rates, SALES_MANAGER)

	def metal_pricing():
		q = frappe.get_doc("Quotation", make_quotation(X.e1))
		line = q.items[0]
		ok(line.metal_linked and line.metal == "Copper" and flt(line.metal_kg_per_unit) == 38, "metal line from enquiry")
		ok(flt(line.metal_rate) == 900 and flt(line.rate) == 38 * 900 + 18000, f"rate {line.rate}")
		ok(flt(line.floor_rate) == round(38 * 900 * 1.15, 2), f"floor {line.floor_rate}")
		ok(flt(q.total_copper_kg) == 38 * 120 and flt(q.total_metal_value) == 38 * 900 * 120, "metal totals")
		ok(not q.items[1].metal_linked and flt(q.items[1].rate) == 38000, "plain line keeps its rate")
		ok(not q.below_floor, "not below floor")
		# floor control: a 30% discount takes the line below metal cost + 15%
		line.discount_percentage = 30
		q.save()
		ok(q.below_floor and q.below_floor_rows == "1", "below floor flagged")
		X.floor_q = q.name
		return f"line 1: 38 kg x 900 + 18,000 = {38 * 900 + 18000}; floor {line.floor_rate}; at 30% off: below floor"

	check("3.3b quotation line priced from metal: kg x dated rate + conversion; floor flagged", metal_pricing, SALES_USER)
	expect_error("3.3c sales user cannot submit below the floor price",
		lambda: frappe.get_doc("Quotation", X.floor_q).submit(), "floor", SALES_USER)

	def approve_floor():
		from entraco_crm.entraco_crm.metal_pricing import approve_below_floor

		approve_below_floor(X.floor_q, "Strategic account, matched L1")
		q = frappe.get_doc("Quotation", X.floor_q)
		ok(q.floor_approved_by == SALES_MANAGER, q.floor_approved_by)
		q.items[0].discount_percentage = 35
		q.save()
		ok(not q.floor_approved_by, "approval dropped when the price goes lower again")
		frappe.delete_doc("Quotation", q.name)
		return "approved, then reset by a further discount"

	check("3.3d sales manager approves below floor; a lower price needs fresh approval", approve_floor, SALES_MANAGER)

	def stale():
		q = frappe.get_doc("Quotation", make_quotation(X.e1))
		q.metal_rate_date = add_days(nowdate(), -10)
		q.copper_rate = 0
		q.save()
		ok(flt(q.copper_rate) == 850 and flt(q.items[0].rate) == 38 * 850 + 18000, "priced at the old rate")
		X.stale_q = q.name
		return q.name

	check("3.3e quotation priced on a 10-day-old copper rate", stale, SALES_USER)
	expect_error("3.3f stale metal rate blocks submit", lambda: frappe.get_doc("Quotation", X.stale_q).submit(), "older than", SALES_USER)

	def refresh():
		from entraco_crm.entraco_crm.metal_pricing import refresh_metal_rates

		refresh_metal_rates(X.stale_q)
		q = frappe.get_doc("Quotation", X.stale_q)
		ok(str(q.metal_rate_date) == nowdate() and flt(q.items[0].rate) == 38 * 900 + 18000, "re-priced at today's rate")
		frappe.delete_doc("Quotation", q.name)
		return "re-priced at 900"

	check("3.3g Refresh Metal Rates re-prices the draft at today's rate", refresh, SALES_USER)

	def quotation():
		name = make_quotation(X.e1)
		q = frappe.get_doc("Quotation", name)
		ok(q.busduct_enquiry == X.e1 and q.busduct_project == X.project, "links on quotation")
		ok(len(q.items) == 2 and q.items[0].item_code == "BUSDUCT-ETO", [i.item_code for i in q.items])
		ok("4000 A" in q.items[0].description, q.items[0].description)
		q.price_basis = "Price Variation (metal) Clause"
		q.save()
		q.submit()
		e = frappe.get_doc("Busduct Enquiry", X.e1)
		ok(e.status == "Quoted" and e.quotation == name and e.quotation_revision == 0, (e.status, e.quotation))
		ok(flt(e.offer_value) == flt(q.net_total) and flt(e.offer_value_inr) == flt(q.net_total), "offer value")
		ok(str(e.offer_submission_date) == str(q.transaction_date), "submission date")
		X.q1 = name
		return f"{name} net {q.net_total}; enquiry {e.status}, days after clearance {e.days_for_submission}"

	check("3.3 quotation (F-Sales-02) made, submitted; enquiry becomes Quoted", quotation, SALES_USER)

	def revision():
		q = frappe.get_doc("Quotation", X.q1)
		q.cancel()
		amended = frappe.copy_doc(q)
		amended.amended_from = q.name
		amended.docstatus = 0
		for row in amended.items:
			row.rate = flt(row.rate) * 0.97
		amended.insert()
		amended.submit()
		e = frappe.get_doc("Busduct Enquiry", X.e1)
		ok(amended.quotation_revision == 1, amended.quotation_revision)
		ok(e.quotation == amended.name and e.quotation_revision == 1 and e.status == "Quoted", (e.quotation, e.status))
		X.q2 = amended.name
		return f"{amended.name} Rev.{amended.quotation_revision} net {amended.net_total}"

	check("3.4 revised quotation (cancel + amend) becomes Rev. 1 on the enquiry", revision, SALES_MANAGER)

	# ---------------------------------------------------------------- 4. follow-up and reminders
	def follow_up():
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.add_follow_up("Client asked for 3% discount, sent Rev.1", "Call", nowdate())
		d.reload()
		ok(str(d.next_follow_up_date) == nowdate(), d.next_follow_up_date)
		from entraco_crm.tasks.reminders import send_daily_reminders

		send_daily_reminders()
		ok(frappe.db.exists("ToDo", {"reference_name": X.e1, "allocated_to": SALES_USER, "status": "Open"}), "follow-up reminder")
		return d.next_follow_up_date

	check("4.1 follow-up logged; daily job raises the follow-up reminder", follow_up, SALES_USER)

	# ---------------------------------------------------------------- 5. the OEM's enquiry is lost
	def lost():
		competitor = frappe.db.get_value("Competitor", {"competitor_name": "Rival Busways"}) or frappe.get_doc(
			{"doctype": "Competitor", "competitor_name": "Rival Busways"}).insert(ignore_permissions=True).name
		d = frappe.get_doc("Busduct Enquiry", X.e2)
		d.mark_lost("Price Higher than Competitor", competitor, 4500000, "L1 by 6%")
		d.reload()
		ok(d.status == "Lost" and d.is_lost and d.lost_to_competitor == competitor, d.status)
		return d.status

	check("5.1 OEM enquiry marked lost to a competitor", lost, SALES_USER)

	# ---------------------------------------------------------------- 6. PO -> order acknowledgement -> sales order
	from entraco_crm.order_booking.api import make_order_acknowledgement, make_sales_order

	def oa():
		name = make_order_acknowledgement(X.e1, f"PO/{TAG}/01", nowdate(), add_days(nowdate(), 60))
		d = frappe.get_doc("Order Acknowledgement", name)
		ok(d.quotation == X.q2 and d.customer == X.customer and len(d.items) == 2, "prefilled from quotation")
		ok(d.price_basis == "Price Variation (metal) Clause" and flt(d.copper_basis_rate) == 900, "copper basis carried")
		ok(d.job_no == name, d.job_no)
		X.oa = name
		return f"{name} job {d.job_no}"

	check("6.1 PO received: order acknowledgement (F-SALES-06) drafted from the quotation", oa, SALES_USER)

	expect_error("6.2 approval blocked until the contract review is complete",
		lambda: frappe.get_doc("Order Acknowledgement", X.oa).submit(), "order review", SALES_MANAGER)
	expect_error("6.3 sales user cannot approve the acknowledgement", lambda: _review_and_submit(X.oa), None, SALES_USER)

	def approve():
		_review_and_submit(X.oa)
		d = frappe.get_doc("Order Acknowledgement", X.oa)
		e = frappe.get_doc("Busduct Enquiry", X.e1)
		ok(d.approved_by == SALES_MANAGER, d.approved_by)
		ok(e.status == "PO Received" and e.po_no == d.po_no, e.status)
		return e.status

	check("6.4 sales manager completes review and approves; enquiry PO Received", approve, SALES_MANAGER)

	def so_without_oa():
		from erpnext.selling.doctype.quotation.quotation import make_sales_order as q2so

		frappe.db.set_value("Order Acknowledgement", X.oa, "docstatus", 0)  # hide the approval for this check only
		so = q2so(X.q2)
		so.delivery_date = add_days(nowdate(), 30)
		for r in so.items:
			r.delivery_date = so.delivery_date
		so.po_no = "X"
		so.insert()
		so.submit()

	expect_error("6.5 sales order from an enquiry quotation needs an approved acknowledgement", so_without_oa,
		"order acknowledgement", SALES_MANAGER)

	def sales_order():
		name = make_sales_order(X.oa)
		so = frappe.get_doc("Sales Order", name)
		ok(so.busduct_enquiry == X.e1 and so.order_acknowledgement == X.oa and so.po_no == f"PO/{TAG}/01", "links on SO")
		so.submit()
		e = frappe.get_doc("Busduct Enquiry", X.e1)
		ok(e.status == "Order Received" and e.sales_order == name and flt(e.order_value) == flt(so.base_net_total), e.status)
		ok(frappe.db.get_value("Order Acknowledgement", X.oa, "sales_order") == name, "SO on acknowledgement")
		ok(frappe.db.get_value("Quotation", X.q2, "status") == "Ordered", "quotation ordered")
		ok(so.price_basis == "Price Variation (metal) Clause" and flt(so.copper_rate) == 900, "copper basis locked on the order")
		ok(so.items[0].metal_linked and flt(so.items[0].metal_kg_per_unit) == 38, "metal content on order lines")
		X.so = name
		return f"{name} {so.base_net_total}; enquiry {e.status}"

	check("6.6 sales order made from the approved acknowledgement; enquiry Order Received", sales_order, SALES_MANAGER)

	def dispatch_pv():
		from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

		dn = make_delivery_note(X.so)
		dn.items = [r for r in dn.items if r.item_code == "BUSDUCT-ETO" and r.so_detail == frappe.get_doc("Sales Order", X.so).items[0].name]
		dn.items[0].qty = 50
		dn.insert()
		dn.submit()
		X.dn = dn.name
		frappe.get_doc({"doctype": "Metal Rate", "metal": "Copper", "rate_date": nowdate(), "rate": 960, "source": "LME"}).insert()
		from entraco_crm.order_booking.report.price_variation_statement.price_variation_statement import execute as pv
		from entraco_crm.order_booking.report.open_order_metal_exposure.open_order_metal_exposure import execute as exposure

		rows = [r for r in pv(frappe._dict(from_date=add_days(nowdate(), -1), to_date=nowdate(), sales_order=X.so))[1]]
		ok(len(rows) == 1 and flt(rows[0]["metal_kg"]) == 1900 and flt(rows[0]["pv_amount"]) == 1900 * 60, rows)
		ex = [r for r in exposure(frappe._dict(customer=X.customer))[1] if r["sales_order"] == X.so]
		ok(ex and flt(ex[0]["pending_kg"]) == 70 * 38 and flt(ex[0]["pv_recoverable"]) == 70 * 38 * 60, ex)
		return f"50 m dispatched = 1,900 kg Cu; basis 900, rate now 960: PV {1900 * 60:,}; open 2,660 kg recoverable {2660 * 60:,}"

	check("6.7 dispatch on a PV-clause order: price variation and open-order exposure at the new copper rate",
		dispatch_pv, SALES_MANAGER)

	# ---------------------------------------------------------------- 7. registers
	def reports():
		out = []
		f = {"company": company, "from_date": add_days(nowdate(), -30), "to_date": add_days(nowdate(), 1)}
		for module, report, extra, expect in (
			("enquiry_management", "enquiry_register", {}, X.e1),
			("enquiry_management", "project_enquiry_summary", {"busduct_project": X.project}, X.e2),
			("enquiry_management", "marketing_plan_vs_achievement", {}, X.e1),
			("enquiry_management", "lost_order_register", {}, X.e2),
			("enquiry_management", "enquiry_conversion_summary", {"group_by": "Sales Office"}, "Ahmedabad"),
			("order_booking", "po_register", {}, X.so),
			("order_booking", "client_list", {}, X.customer),
			("order_booking", "price_variation_statement", {}, X.so),
			("order_booking", "open_order_metal_exposure", {}, X.so),
		):
			mod = frappe.get_module(f"entraco_crm.{module}.report.{report}.{report}")
			res = mod.execute(frappe._dict({**f, **extra}))
			data = res[1]
			ok(expect in frappe.as_json(data), f"{report}: {expect} missing")
			out.append(f"{report}:{len(data)}")
		return ", ".join(out)

	check("7.1 all nine registers / reports run and show the scenario", reports, SALES_MANAGER)

	def prints():
		out = []
		for doctype, name, fmt, expect in (("Quotation", X.q2, "Busduct Quotation", "Metal Basis"),
				("Busduct Data Sheet", frappe.db.get_value("Busduct Enquiry", X.e1, "data_sheet"), "Busduct Data Sheet", "F-Sales-03"),
				("Order Acknowledgement", X.oa, "Order Acknowledgement", "F-Sales-06")):
			html = frappe.get_print(doctype, name, print_format=fmt)
			ok(expect in html and "Traceback" not in html, f"{fmt} rendered")
			out.append(f"{fmt}: {len(html)} chars")
		return ", ".join(out)

	check("7.2 print formats render (quotation, data sheet, order acknowledgement)", prints, SALES_MANAGER)

	# ---------------------------------------------------------------- 8. reversal
	def cancel_order():
		frappe.get_doc("Delivery Note", X.dn).cancel()
		frappe.get_doc("Sales Order", X.so).cancel()
		e = frappe.get_doc("Busduct Enquiry", X.e1)
		ok(e.status == "PO Received" and not e.sales_order, e.status)
		return e.status

	check("8.1 cancelling the dispatch and sales order puts the enquiry back to PO Received", cancel_order, SALES_MANAGER)

	# ---------------------------------------------------------------- results
	frappe.set_user("Administrator")
	passed = sum(1 for r in RESULTS if r[0] == "PASS")
	print(f"\n{'=' * 70}\nEntraco CRM enquiry-to-order scenario: {passed}/{len(RESULTS)} passed\n{'=' * 70}")
	for status, name, out in RESULTS:
		print(f"[{status}] {name}" + (f"\n        {out}" if out else ""))
	return {"passed": passed, "total": len(RESULTS)}


def _review_and_submit(name):
	d = frappe.get_doc("Order Acknowledgement", name)
	for f in ("technical_review", "commercial_review", "payment_terms_review", "delivery_review"):
		d.set(f, 1)
	d.save()
	d.submit()


def ensure_company():
	if frappe.get_all("Company", limit=1):
		return
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = nowdate()[:4]
	setup_complete({
		"language": "English", "country": "India", "timezone": "Asia/Kolkata", "currency": "INR",
		"full_name": "Test Admin", "email": "test.admin@entraco.test", "password": "Test@12345",
		"company_name": "Entraco BKS Test", "company_abbr": "EBT", "chart_of_accounts": "Standard",
		"fy_start_date": f"{year}-04-01" if nowdate()[5:7] >= "04" else f"{int(year) - 1}-04-01",
		"fy_end_date": f"{int(year) + 1}-03-31" if nowdate()[5:7] >= "04" else f"{year}-03-31",
		"setup_demo": 0,
	})
	frappe.db.commit()
