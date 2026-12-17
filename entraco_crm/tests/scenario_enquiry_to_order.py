"""End-to-end scenario: one client project, enquiries from two contractors and an OEM, technical clearance,
data sheet, index-linked quotation (copper, steel, epoxy and tin content x dated index rates + conversion value,
floor price and per-material stale-rate controls) with a revision, follow-ups, a lost order, order acknowledgement
with contract review and the material basis rates,
sales order, a dispatch with its price variation, all registers, and the reversal of an order.

Run on a TEST site only (it creates users, customers, quotations and sales orders):

    bench --site <test-site> execute entraco_crm.tests.scenario_enquiry_to_order.run

On a fresh site with no company it first completes the setup wizard (India, INR).
"""

import time
import traceback

import frappe
from frappe.utils import add_days, flt, nowdate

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
	# India Compliance sites need an HSN code on every item
	HSN = {"gst_hsn_code": "85371000"} if frappe.get_meta("Item").has_field("gst_hsn_code") else {}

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
		ok(d.busduct_types == "Sandwich Busduct, Tap-off Box", d.busduct_types)
		ok(str(d.submission_due_date) == str(add_days(d.enquiry_date, 7)), "default due date")
		ok(d.name.startswith("EBB-"), d.name)
		return f"{d.name} {d.status} {d.total_qty_mtr} m, est {d.estimated_value}"

	check("1.2 enquiry from contractor A (F-SALES-01 fields, scope totals, due date)", first_enquiry, SALES_USER)

	def new_busduct_type():
		ok(frappe.db.count("Busduct Type") >= 8, "busduct types seeded")
		name = f"Flexible Busbar Link {TAG}"
		frappe.get_doc({"doctype": "Busduct Type", "busduct_type_name": name, "register_column": "Busbars"}).insert()
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.append("items", {"product_type": name, "rating_amp": 4000, "quantity": 4, "uom": "Nos", "estimated_rate": 25000})
		d.save()
		ok(d.busduct_types == f"Sandwich Busduct, Tap-off Box, {name}", d.busduct_types)
		from entraco_crm.enquiry_management.report.enquiry_register.enquiry_register import get_data

		row = next(r for r in get_data(frappe._dict(from_date=add_days(nowdate(), -1), to_date=nowdate())) if r["name"] == X.e1)
		ok(row["busbars"] == "4000A x 4 Nos" and row["others"] == "Tap-off Box 400A x 12 Nos", (row["busbars"], row["others"]))
		X.new_type = name
		return f"{name} added from the line; register columns: busbars '{row['busbars']}', others '{row['others']}'"

	check("1.2b sales user adds a new Busduct Type on an enquiry line; enquiry register places it", new_busduct_type, SALES_USER)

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
		frappe.get_doc({"doctype": "File", "file_name": f"SLD {TAG}.txt", "content": "single line diagram", "is_private": 1,
			"attached_to_doctype": "Busduct Enquiry", "attached_to_name": X.e1}).insert()
		d.forward_for_clearance(DESIGN_USER, "Check 4000A rating and route")
		d.reload()
		ok(d.status == "Under Technical Clearance", d.status)
		task = frappe.get_doc("Design Input Task", {"busduct_enquiry": X.e1, "task_type": "Technical Clearance"})
		ok(task.assigned_to == DESIGN_USER and task.status == "Open" and task.project_name == d.project_name, "design task")
		ok(len(task.inputs) == 1 and task.inputs[0].document_type == "SLD", [i.document_type for i in task.inputs])
		ok(frappe.db.exists("ToDo", {"reference_type": "Design Input Task", "reference_name": task.name, "allocated_to": DESIGN_USER,
			"status": "Open"}), "assigned to the design engineer")
		X.tc_task = task.name
		return f"{task.name} to {task.assigned_to}, due {task.required_by}, inputs: {task.inputs[0].description}"

	check("2.1 forwarded for technical clearance: a design input task with the enquiry's SLD, assigned to design", forward, SALES_USER)

	def design_task():
		from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import make_design_task

		name = make_design_task(X.e1, "GA / Layout Drawing", DESIGN_USER, add_days(nowdate(), -1), "GA for riser 1")
		from entraco_crm.tasks.reminders import remind_overdue_design_tasks

		remind_overdue_design_tasks()
		ok(frappe.db.exists("ToDo", {"reference_name": X.e1, "allocated_to": SALES_USER, "status": "Open",
			"description": ("like", f"%{name}%overdue%")}), "overdue design task reminds the enquiry owner")
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.run_method("onload")
		ok(len(d.get_onload().design_tasks) == 2, "enquiry lists its design tasks")
		X.ga_task = name
		return f"{name} raised, overdue reminder to the enquiry owner"

	check("2.1b sales user raises a GA drawing task; overdue task reminds the enquiry owner", design_task, SALES_USER)

	def design_complete():
		t = frappe.get_doc("Design Input Task", X.ga_task)
		t.status = "Completed"
		t.save()

	expect_error("2.1c a design task cannot be completed without its result", design_complete, "result", DESIGN_USER)

	def design_complete_ok():
		t = frappe.get_doc("Design Input Task", X.ga_task)
		t.status, t.result, t.design_remarks = "Completed", "Input Provided", "GA rev 0 attached"
		t.save()
		ok(t.completed_on and not frappe.db.exists("ToDo", {"reference_name": t.name, "status": "Open"}), "assignment closed")
		return f"{t.name} completed in {t.days_taken} days"

	check("2.1d design engineer completes the GA task; its assignment closes", design_complete_ok, DESIGN_USER)

	def cleared():
		d = frappe.get_doc("Busduct Enquiry", X.e1)
		d.mark_cleared("Cleared, 4000A Cu sandwich OK")
		d.reload()
		ok(d.status == "Technically Cleared", d.status)
		ok(d.cleared_on and d.days_for_clearance == 0, d.days_for_clearance)
		ok(frappe.db.get_value("Design Input Task", X.tc_task, ["status", "result"]) == ("Completed", "Cleared"), "clearance task closed")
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

	def map_formula():
		ok(frappe.db.get_value("PV Formula", "IEEMA - Copper Busduct", "fixed_portion_pct") == 15, "IEEMA formula seeded, fixed 15%")
		c = frappe.get_doc("Customer", X.customer)
		c.pv_formula = "Straight Index - All Materials"
		c.save()
		return c.pv_formula

	check("3.2a customer mapped to the straight-index PV formula", map_formula, SALES_MANAGER)

	# line 1 content per metre: 38 kg copper (from the enquiry), and from the item: 12 kg CRCA steel, 0.5 kg epoxy, 0.05 kg tin
	CONTENT = {"Copper": 38, "Steel - CRCA Sheet": 12, "Epoxy Powder Coating": 0.5, "Tin": 0.05}
	TODAY = {"Copper": 900, "Steel - CRCA Sheet": 80, "Epoxy Powder Coating": 400, "Tin": 3000}
	OLD = {"Copper": 850, "Steel - CRCA Sheet": 80, "Epoxy Powder Coating": 400, "Tin": 2900}

	def cost(rates):
		return sum(CONTENT[m] * rates[m] for m in CONTENT)

	def index_rates():
		from entraco_crm.entraco_crm.index_pricing import get_index_rate

		ok(frappe.db.count("Price Index") >= 15, "metals and critical materials seeded")
		rows = [(m, OLD[m], -10, "MCX") for m in OLD] + [("Copper", 900, 0, "MCX"), ("Tin", 3000, 0, "MCX"), ("Aluminium", 250, 0, "MCX")]
		for material, rate, days, source in rows:
			key = {"material": material, "rate_date": add_days(nowdate(), days), "source": source}
			if frappe.db.exists("Price Index Rate", key):
				frappe.db.set_value("Price Index Rate", key, "rate", rate)
			else:
				frappe.get_doc({"doctype": "Price Index Rate", **key, "rate": rate}).insert()
		# rates other runs of this scenario left (the dispatch step adds LME / JPC rates)
		frappe.db.delete("Price Index Rate", {"rate_date": (">=", add_days(nowdate(), -9)), "source": ("in", ("LME", "JPC (Steel)"))})
		ok(flt(get_index_rate("Copper").rate) == 900, "latest copper rate")
		ok(flt(get_index_rate("Copper", add_days(nowdate(), -5)).rate) == 850, "copper rate as on an earlier date")
		ok(flt(get_index_rate("Steel - CRCA Sheet").rate) == 80, "steel rate carried from 10 days ago")
		return "Cu 850 / Tin 2900 (10 days ago), Cu 900 / Tin 3000 / Al 250 (today), CRCA 80 and epoxy 400 (10 days ago)"

	check("3.3a price index master: dated rates of metals and critical materials", index_rates, SALES_MANAGER)

	def item_materials():
		from entraco_crm.enquiry_management.api import default_busduct_item

		item = frappe.get_doc("Item", default_busduct_item())
		item.set("index_materials", [])
		for material, qty in (("Copper", 40), ("Steel - CRCA Sheet", 12), ("Epoxy Powder Coating", 0.5), ("Tin", 0.05)):
			item.append("index_materials", {"material": material, "qty_per_unit": qty})
		item.save(ignore_permissions=True)
		return ", ".join(f"{r.material} {r.qty_per_unit}" for r in item.index_materials)

	check("3.3a2 item carries its index materials per metre", item_materials)

	def index_pricing():
		q = frappe.get_doc("Quotation", make_quotation(X.e1))
		line = q.items[0]
		content = {c.material: flt(c.qty_per_unit) for c in q.material_content if c.line_key == line.line_key}
		ok(line.metal_linked and content == CONTENT, f"content from enquiry (Cu 38) and item: {content}")
		basis = {b.material: flt(b.rate) for b in q.material_basis}
		ok(basis == TODAY, f"basis {basis}")
		ok(q.price_basis == "Price Variation Clause" and q.pv_formula == "Straight Index - All Materials"
			and q.pv_method == "Straight Index", "PV clause and formula from the customer")
		ok(flt(line.metal_cost_per_unit) == cost(TODAY) and flt(line.rate) == cost(TODAY) + 18000, f"rate {line.rate}")
		ok(flt(line.floor_rate) == round(cost(TODAY) * 1.15, 2), f"floor {line.floor_rate}")
		steel = next(b for b in q.material_basis if b.material == "Steel - CRCA Sheet")
		ok(flt(steel.total_qty) == 12 * 120 and flt(q.total_metal_value) == cost(TODAY) * 120, "material totals")
		ok(not q.items[1].metal_linked and flt(q.items[1].rate) == 38000, "plain line keeps its rate")
		ok(not q.below_floor, "not below floor")
		# floor control: a 30% discount takes the line below material cost + 15%
		line.discount_percentage = 30
		q.save()
		ok(q.below_floor and q.below_floor_rows == "1", "below floor flagged")
		X.floor_q = q.name
		return (f"line 1: Cu 38x900 + CRCA 12x80 + epoxy 0.5x400 + tin 0.05x3000 = {cost(TODAY):,.0f} + 18,000 conversion "
			f"= {cost(TODAY) + 18000:,.0f}; floor {line.floor_rate}; at 30% off: below floor")

	check("3.3b quotation line priced from all its materials x dated index rates + conversion; floor flagged", index_pricing, SALES_USER)
	expect_error("3.3c sales user cannot submit below the floor price",
		lambda: frappe.get_doc("Quotation", X.floor_q).submit(), "floor", SALES_USER)

	def approve_floor():
		from entraco_crm.entraco_crm.index_pricing import approve_below_floor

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
		q.set("material_basis", [])
		# a material added by hand on line 1 (by line no.)
		q.append("material_content", {"line_no": 1, "material": "Aluminium", "qty_per_unit": 1})
		q.save()

	expect_error("3.3e a material with no index rate on the pricing date cannot be priced", stale, "Aluminium", SALES_USER)

	def stale_ok():
		q = frappe.get_doc("Quotation", make_quotation(X.e1))
		q.metal_rate_date = add_days(nowdate(), -10)
		q.set("material_basis", [])
		q.save()
		ok(flt(q.items[0].rate) == cost(OLD) + 18000, f"priced at the old rates: {q.items[0].rate}")
		X.stale_q = q.name
		return f"{q.name}: {cost(OLD) + 18000:,.0f}"

	check("3.3e2 quotation priced on 10-day-old index rates", stale_ok, SALES_USER)

	def stale_blocked():
		frappe.get_doc("Quotation", X.stale_q).submit()

	expect_error("3.3f copper and tin rates past their 7-day validity block submit (steel and epoxy have 30 / 90 days)",
		stale_blocked, "Copper", SALES_USER)

	def stale_message():
		from entraco_crm.entraco_crm.index_pricing import get_stale_materials

		stale = get_stale_materials(X.stale_q)
		ok(len(stale) == 2 and stale[0].startswith("Copper") and stale[1].startswith("Tin"), stale)
		return "; ".join(stale)

	check("3.3f2 only the materials past their own validity are flagged", stale_message, SALES_USER)

	def refresh():
		from entraco_crm.entraco_crm.index_pricing import refresh_index_rates

		refresh_index_rates(X.stale_q)
		q = frappe.get_doc("Quotation", X.stale_q)
		ok(str(q.metal_rate_date) == nowdate() and flt(q.items[0].rate) == cost(TODAY) + 18000, "re-priced at today's rates")
		steel = next(b for b in q.material_basis if b.material == "Steel - CRCA Sheet")
		ok(str(steel.rate_date) == add_days(nowdate(), -10), "steel keeps its latest (10-day-old) index rate")
		frappe.delete_doc("Quotation", q.name)
		return "re-priced at today's rates"

	check("3.3g Refresh Index Rates re-prices the draft at today's rates", refresh, SALES_USER)

	def discount():
		q = frappe.get_doc("Quotation", make_quotation(X.e1))
		q.apply_discount_on, q.additional_discount_percentage = "Net Total", 8
		q.save()
		ok(flt(q.max_discount_pct) == 8 and q.discount_approval_required, f"discount {q.max_discount_pct}")
		X.disc_q = q.name
		return f"{q.name}: 8% discount, sales user limit 5%"

	check("3.3h discount limits by role (Settings): an 8% discount is above the sales user's 5%", discount, SALES_USER)
	expect_error("3.3i sales user cannot submit above the limit", lambda: frappe.get_doc("Quotation", X.disc_q).submit(),
		"above your limit", SALES_USER)

	def approve_discount_ok():
		from entraco_crm.entraco_crm.discount_approval import approve_discount

		approve_discount(X.disc_q, "Matching L1, 8% agreed")
		q = frappe.get_doc("Quotation", X.disc_q)
		ok(q.discount_approved_by == SALES_MANAGER and flt(q.discount_approved_pct) == 8, q.discount_approved_by)
		return "approved by the sales manager (limit 10%)"

	check("3.3j sales manager (limit 10%) approves the 8% discount", approve_discount_ok, SALES_MANAGER)

	def submit_ok_after_approval():
		from entraco_crm.entraco_crm.discount_approval import quotation_before_submit

		q = frappe.get_doc("Quotation", X.disc_q)
		quotation_before_submit(q)
		q.additional_discount_percentage = 12
		q.save()
		ok(not q.discount_approved_by, "approval dropped when the discount goes above what was approved")
		return "submit allowed at 8%; approval reset at 12%"

	check("3.3k the approval lets the sales user submit; a bigger discount needs a fresh approval", submit_ok_after_approval, SALES_USER)

	def manager_over_limit():
		from entraco_crm.entraco_crm.discount_approval import approve_discount

		approve_discount(X.disc_q, "12%")

	expect_error("3.3l a 12% discount is above the sales manager's 10%: only the next role can approve", manager_over_limit,
		"System Manager", SALES_MANAGER)
	frappe.delete_doc("Quotation", X.disc_q, force=True)
	frappe.db.commit()

	def quotation():
		name = make_quotation(X.e1)
		q = frappe.get_doc("Quotation", name)
		ok(q.busduct_enquiry == X.e1 and q.busduct_project == X.project, "links on quotation")
		ok(len(q.items) == 3 and q.items[0].item_code == "BUSDUCT-ETO", [i.item_code for i in q.items])
		ok([i.busduct_type for i in q.items] == ["Sandwich Busduct", "Tap-off Box", X.new_type], [i.busduct_type for i in q.items])
		ok("4000 A" in q.items[0].description, q.items[0].description)
		q.price_basis = "Price Variation Clause"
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

	def send_messages():
		from entraco_crm.messaging import get_message, send

		m = get_message("Quotation", X.q2)
		ok(m["template"] == "Quotation to Customer" and m["mobile"] == "9800000000" and m["email"] == f"rahul.{TAG}@example.com",
			"recipients from the quotation / enquiry")
		ok(X.q2 in m["message"] and "key=" in m["message"] and "Rev. 1" in m["subject"], m["subject"])
		out = send("Quotation", X.q2, whatsapp=1, mobile=m["mobile"], message=m["message"], template=m["template"])
		ok(out["whatsapp_url"].startswith("https://wa.me/919800000000?text="), out)
		ok(frappe.db.exists("Communication", {"reference_name": X.q2, "communication_medium": "Chat"}), "WhatsApp logged on the quotation")
		# the PDF link opens without a login
		from frappe.www.printview import validate_print_permission

		key = m["message"].split("key=")[1].split("&")[0]
		frappe.set_user("Guest")
		frappe.form_dict.key = key
		validate_print_permission(frappe.get_doc("Quotation", X.q2))
		frappe.form_dict.key = None
		frappe.set_user(SALES_USER)
		t = get_message("Design Input Task", X.tc_task)
		ok(t["template"] == "Design Input Request" and t["email"] == DESIGN_USER, t["email"])
		return f"WhatsApp link to +91 98000 00000 with the quotation and its PDF link; design request to {t['email']}"

	check("4.2 quotation sent on WhatsApp from its template (click-to-chat), logged; PDF link opens without login", send_messages, SALES_USER)
	expect_error("4.3 email needs the site's outgoing email account (set up on site)", lambda: __import__("entraco_crm.messaging",
		fromlist=["send"]).send("Quotation", X.q2, email=1, recipients_email="a@example.com", subject="s", message="m"),
		"outgoing email", SALES_USER)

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
		ok(d.quotation == X.q2 and d.customer == X.customer and len(d.items) == 3, "prefilled from quotation")
		ok(d.items[0].busduct_type == "Sandwich Busduct" and d.items[2].busduct_type == X.new_type, "busduct type on OA lines")
		basis = {b.material: flt(b.rate) for b in d.material_basis}
		ok(d.price_basis == "Price Variation Clause" and basis == TODAY, f"basis carried {basis}")
		ok(d.pv_formula == "Straight Index - All Materials" and d.pv_method == "Straight Index", "PV formula carried")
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
		basis = {b.material: flt(b.rate) for b in so.material_basis}
		ok(so.price_basis == "Price Variation Clause" and basis == TODAY, f"basis locked on the order {basis}")
		ok(so.pv_method == "Straight Index", "PV formula frozen on the order")
		content = {c.material: flt(c.qty_per_unit) for c in so.material_content if c.line_key == so.items[0].line_key}
		ok(so.items[0].metal_linked and content == CONTENT, f"material content on order lines {content}")
		ok([i.busduct_type for i in so.items] == ["Sandwich Busduct", "Tap-off Box", X.new_type], "busduct type on SO lines")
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
		frappe.get_doc({"doctype": "Price Index Rate", "material": "Copper", "rate_date": nowdate(), "rate": 960, "source": "LME"}).insert()
		frappe.get_doc({"doctype": "Price Index Rate", "material": "Steel - CRCA Sheet", "rate_date": nowdate(), "rate": 86,
			"source": "JPC (Steel)"}).insert()
		from entraco_crm.order_booking.report.open_order_material_exposure.open_order_material_exposure import execute as exposure
		from entraco_crm.order_booking.report.price_variation_statement.price_variation_statement import execute as pv

		rows = {r["index"]: r for r in pv(frappe._dict(from_date=add_days(nowdate(), -1), to_date=nowdate(), sales_order=X.so))[1] if not r.get("is_total_row")}
		ok(set(rows) == set(CONTENT), f"one PV row per material: {list(rows)}")
		ok(flt(rows["Copper"]["index_qty"]) == 1900 and flt(rows["Copper"]["pv_amount"]) == 1900 * 60, rows["Copper"])
		ok(flt(rows["Steel - CRCA Sheet"]["index_qty"]) == 600 and flt(rows["Steel - CRCA Sheet"]["pv_amount"]) == 600 * 6,
			rows["Steel - CRCA Sheet"])
		ok(flt(rows["Tin"]["pv_amount"]) == 0 and flt(rows["Epoxy Powder Coating"]["pv_amount"]) == 0, "unchanged rates: no PV")
		total = sum(flt(r["pv_amount"]) for r in rows.values())
		ex = {r["index"]: r for r in exposure(frappe._dict(customer=X.customer))[1] if r["sales_order"] == X.so}
		ok(flt(ex["Copper"]["pending_index_qty"]) == 70 * 38 and flt(ex["Copper"]["pv_recoverable"]) == 70 * 38 * 60, ex.get("Copper"))
		ok(flt(ex["Copper"]["cost_change"]) == 70 * 38 * 60 and flt(ex["Copper"]["net_margin_impact"]) == 0, "cost change fully recovered")
		ok(flt(ex["Steel - CRCA Sheet"]["pv_recoverable"]) == 70 * 12 * 6, ex.get("Steel - CRCA Sheet"))
		return (f"50 m dispatched: Cu 1,900 kg x (960-900) = {1900 * 60:,} + CRCA 600 kg x (86-80) = {600 * 6:,}; PV {total:,.0f}. "
			f"Open 70 m recoverable: Cu {70 * 38 * 60:,} + CRCA {70 * 12 * 6:,}")

	check("6.7 dispatch on a PV-clause order: price variation per material and open-order exposure at new copper and steel rates",
		dispatch_pv, SALES_MANAGER)

	IEEMA = {"IEEMA Copper Wire Bars": (800, 880), "IEEMA CRCA Sheet": (70, 70), "WPI All Commodities": (150, 153),
		"CPI-IW All India": (130, 130)}

	def ieema():
		from entraco_crm.entraco_crm.index_pricing import compute_pv

		for index, (base, new) in IEEMA.items():
			for days, value in ((-40, base), (-15, new)):
				key = {"material": index, "rate_date": add_days(nowdate(), days), "source": "IEEMA"}
				if frappe.db.exists("Price Index Rate", key):
					frappe.db.set_value("Price Index Rate", key, "rate", value)
				else:
					frappe.get_doc({"doctype": "Price Index Rate", **key, "rate": value}).insert()
		d = enquiry(f"Gridline Switchgear {TAG}", "OEM / Panel Builder", [
			{"product_type": "Sandwich Busduct", "rating_amp": 2500, "conductor": "Copper", "quantity": 80, "uom": "Mtr",
				"metal_kg_per_unit": 24, "conversion_value_per_unit": 12000},
		], mep_contractor="", clearance_required=0)
		customer = create_customer(d.name)
		frappe.db.set_value("Customer", customer, "pv_formula", "IEEMA - Copper Busduct")
		q = frappe.get_doc("Quotation", make_quotation(d.name))
		ok(q.price_basis == "Price Variation Clause" and q.pv_method == "IEEMA" and flt(q.pv_fixed_pct) == 15, "IEEMA clause from customer")
		ok(int(q.pv_reference_lag_days) == 30, q.pv_reference_lag_days)
		base = {c.price_index: (flt(c.base_value), str(c.base_date)) for c in q.pv_components}
		ok(base == {k: (v[0], add_days(nowdate(), -40)) for k, v in IEEMA.items()}, f"base values frozen {base}")
		html = frappe.get_print("Quotation", q.name, print_format="Busduct Quotation")
		ok("IEEMA formula" in html and "WPI All Commodities" in html, "IEEMA clause printed")
		# dispatch worth 10,00,000 twenty days from now: reference date = dispatch - 30 days (picks the values of 15 days ago)
		ctx = frappe._dict({**{f: q.get(f) for f in ("price_basis", "pv_method", "pv_reference_lag_days", "pv_ceiling_pct",
			"pv_threshold_pct")}, "components": q.pv_components, "basis": {}, "lines": {}, "rates": {}})
		rows = compute_pv(ctx, None, 1, 1000000, add_days(nowdate(), 20))
		pv = {r.index: round(r.pv, 2) for r in rows}
		ok(pv == {"IEEMA Copper Wire Bars": 50000, "IEEMA CRCA Sheet": 0, "WPI All Commodities": 3000, "CPI-IW All India": 0}, pv)
		ctx.pv_ceiling_pct = 5
		capped = round(sum(r.pv for r in compute_pv(ctx, None, 1, 1000000, add_days(nowdate(), 20))), 2)
		ok(capped == 50000, f"ceiling 5%: {capped}")
		ctx.pv_ceiling_pct, ctx.pv_threshold_pct = 0, 6
		ok(sum(r.pv for r in compute_pv(ctx, None, 1, 1000000, add_days(nowdate(), 20))) == 0, "below 6% threshold: no PV")
		frappe.delete_doc("Quotation", q.name)
		return ("P0 10,00,000: 50% x (880/800 - 1) + 15% x (153/150 - 1) = 50,000 + 3,000 = PV 53,000; "
			"with a 5% ceiling 50,000; with a 6% threshold nil")

	check("6.8 customer mapped to the IEEMA formula: base indices frozen on the quotation; PV = P0/100 x [F + sum(w x I/I0)] - P0",
		ieema, SALES_MANAGER)

	def purchase_variance():
		supplier = frappe.get_doc({"doctype": "Supplier", "supplier_name": f"Hindalco Copper {TAG}", "supplier_group": frappe.get_all("Supplier Group", filters={"is_group": 0}, pluck="name")[0]}).insert().name
		items = {}
		for code, index in ((f"CU-STRIP-{TAG}", "Copper"), (f"CRCA-{TAG}", "Steel - CRCA Sheet")):
			frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": code, "item_group": frappe.get_all("Item Group",
				filters={"is_group": 0}, pluck="name")[0], "stock_uom": "Kg", "is_stock_item": 1, "purchase_price_index": index, **HSN,
				"index_uom_factor": 1}).insert()
			items[index] = code
		X.rm = items
		po = frappe.get_doc({"doctype": "Purchase Order", "supplier": supplier, "company": company, "transaction_date": nowdate(),
			"schedule_date": add_days(nowdate(), 7), "items": [
				{"item_code": items["Copper"], "qty": 1000, "rate": 1000, "schedule_date": add_days(nowdate(), 7)},
				{"item_code": items["Steel - CRCA Sheet"], "qty": 500, "rate": 84, "schedule_date": add_days(nowdate(), 7)}]})
		po.insert()
		cu, st = po.items
		ok(cu.price_index == "Copper" and flt(cu.index_rate) == 960 and flt(cu.index_variance_amount) == 40000, (cu.index_rate,
			cu.index_variance_amount))
		ok(round(flt(cu.index_variance_pct), 2) == 4.17 and flt(st.index_variance_amount) == -1000, (cu.index_variance_pct,
			st.index_variance_amount))
		po.submit()
		from entraco_crm.entraco_crm.report.purchase_index_variance.purchase_index_variance import execute as piv

		rows = {r.price_index: r for r in piv(frappe._dict(document_type="Purchase Order", from_date=nowdate(), to_date=nowdate(),
			supplier=supplier, group_by="Material"))[1]}
		ok(flt(rows["Copper"].variance) == 40000 and flt(rows["Steel - CRCA Sheet"].variance) == -1000, rows)
		X.po = po.name
		return (f"{po.name}: copper strip 1,000 kg at 1,000 vs index 960 = +40,000 (+4.17%, above the 3% alert); "
			"CRCA 500 kg at 84 vs 86 = -1,000")

	check("6.9 purchase-side variance: purchase order lines of index-mapped raw materials against the index on the PO date",
		purchase_variance)

	def content_from_bom():
		from entraco_crm.entraco_crm.bom_content import load_content_from_bom

		group = frappe.get_all("Item Group", filters={"is_group": 0}, pluck="name")[0]
		for code, uom, index in ((f"EPOXY-{TAG}", "Kg", "Epoxy Powder Coating"), (f"BOLT-{TAG}", "Nos", None),
				(f"BD-4000-CU-{TAG}", "Nos", None)):
			frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": code, "item_group": group, "stock_uom": uom,
				"is_stock_item": 1, "purchase_price_index": index, **HSN}).insert()
		# a standard BOM for 10 m of 4000 A Cu sandwich busduct
		bom = frappe.get_doc({"doctype": "BOM", "item": f"BD-4000-CU-{TAG}", "company": company, "quantity": 10,
			"rm_cost_as_per": "Valuation Rate", "items": [
				{"item_code": X.rm["Copper"], "qty": 400, "rate": 960}, {"item_code": X.rm["Steel - CRCA Sheet"], "qty": 120, "rate": 86},
				{"item_code": f"EPOXY-{TAG}", "qty": 5, "rate": 400}, {"item_code": f"BOLT-{TAG}", "qty": 40, "rate": 10}]})
		bom.insert()
		bom.submit()
		expected = {"Copper": 40, "Steel - CRCA Sheet": 12, "Epoxy Powder Coating": 0.5}
		frappe.set_user(SALES_USER)
		d = enquiry(f"Metro Rail EPC {TAG}", "EPC / MEP Contractor", [
			{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "quantity": 60, "uom": "Mtr",
				"bom": bom.name, "conversion_value_per_unit": 18000},
			{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "quantity": 30, "uom": "Mtr",
				"metal_kg_per_unit": 38, "conversion_value_per_unit": 18000},
		], mep_contractor="", clearance_required=0)
		create_customer(d.name)
		q = frappe.get_doc("Quotation", make_quotation(d.name))
		per_line = {}
		for c in q.material_content:
			per_line.setdefault(c.line_no, {})[c.material] = flt(c.qty_per_unit)
		ok(per_line[1] == expected and q.items[0].content_bom == bom.name, f"line 1 from the BOM: {per_line[1]}")
		ok(per_line[2] == CONTENT, f"line 2 from the enquiry kg and the item: {per_line[2]}")
		load_content_from_bom(q.name, 2, bom.name)
		q.reload()
		line2 = {c.material: flt(c.qty_per_unit) for c in q.material_content if c.line_no == 2}
		ok(line2 == expected and flt(q.items[1].rate) == flt(q.items[0].rate), f"line 2 loaded from the BOM: {line2}")
		frappe.delete_doc("Quotation", q.name)
		return (f"{bom.name} (10 m: Cu strip 400 kg, CRCA 120 kg, epoxy 5 kg, bolts 40 Nos) gives per metre Cu 40, CRCA 12, "
			"epoxy 0.5; bolts are not indexed and left out")

	check("6.10 material content of a quotation line from a standard BOM (raw materials summed by price index)", content_from_bom)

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
			("order_booking", "open_order_material_exposure", {}, X.so),
			("entraco_crm", "purchase_index_variance", {"document_type": "Purchase Order", "to_date": nowdate()}, X.po),
		):
			mod = frappe.get_module(f"entraco_crm.{module}.report.{report}.{report}")
			res = mod.execute(frappe._dict({**f, **extra}))
			data = res[1]
			ok(expect in frappe.as_json(data), f"{report}: {expect} missing")
			out.append(f"{report}:{len(data)}")
		return ", ".join(out)

	check("7.1 all ten registers / reports run and show the scenario", reports, SALES_MANAGER)

	def prints():
		out = []
		for doctype, name, fmt, expect in (("Quotation", X.q2, "Busduct Quotation", "Price Index Basis"),
				("Busduct Data Sheet", frappe.db.get_value("Busduct Enquiry", X.e1, "data_sheet"), "Busduct Data Sheet", "F-Sales-03"),
				("Order Acknowledgement", X.oa, "Order Acknowledgement", "F-Sales-06")):
			html = frappe.get_print(doctype, name, print_format=fmt)
			ok(expect in html and "Traceback" not in html, f"{fmt} rendered")
			out.append(f"{fmt}: {len(html)} chars")
		return ", ".join(out)

	check("7.2 print formats render (quotation, data sheet, order acknowledgement)", prints, SALES_MANAGER)

	# ---------------------------------------------------------------- 9. project BOQ, partial enquiries, design revisions
	def boq_project():
		p = frappe.get_doc({"doctype": "Busduct Project", "project_name": f"Pharma Plant Expansion {TAG}", "end_client": "Medica Labs",
			"location": "Sanand", "sector": "Data Centre", "company": company, "boq_items": [
				{"boq_ref": "B-01", "product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "voltage": "LV (415 V)",
					"quantity": 120, "uom": "Mtr", "metal_kg_per_unit": 38},
				{"boq_ref": "B-02", "product_type": "Sandwich Busduct", "rating_amp": 2500, "conductor": "Aluminium", "quantity": 80,
					"uom": "Mtr", "metal_kg_per_unit": 14},
				{"boq_ref": "B-03", "product_type": "Tap-off Box", "rating_amp": 400, "quantity": 12, "uom": "Nos"},
			]}).insert()
		p.boq_items[1].quantity = 85  # edits before any enquiry are not design changes
		p.save()
		ok(not any(r.pending_change for r in p.boq_items) and p.design_revision == 0, "no pending change before enquiries")
		X.bp = p.name
		X.boq = {r.boq_ref: r for r in p.boq_items}
		return f"{p.name}: BOQ B-01..B-03, design Rev. 0"

	check("9.1 project BOQ entered (client's full busduct BOQ)", boq_project, SALES_USER)

	RATES = {"B-01": 0, "B-02": 30000, "B-03": 38000}

	def boq_lines(*refs):
		rows = []
		for ref in refs:
			b = X.boq[ref]
			rows.append({"boq_ref": ref, "project_boq_row": b.name, "boq_revision": 0, "product_type": b.product_type,
				"rating_amp": b.rating_amp, "conductor": b.conductor, "voltage": b.voltage, "quantity": b.quantity, "uom": b.uom,
				"metal_kg_per_unit": b.metal_kg_per_unit, "estimated_rate": RATES[ref],
				"conversion_value_per_unit": {"B-01": 18000, "B-02": 9000}.get(ref, 0)})
		return rows

	def boq_enquiries():
		out = []
		for key, party, refs in (("ea", f"Apex MEP {TAG}", ("B-01", "B-02", "B-03")), ("eb", f"Bharat Electricals {TAG}", ("B-01", "B-03"))):
			d = frappe.get_doc({"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad", "busduct_project": X.bp,
				"party_type": "Electrical Contractor", "customer_name": party, "contact_person": "Site Engineer", "clearance_required": 0,
				"items": boq_lines(*refs)}).insert()
			X[key] = d.name
			out.append(f"{d.name} {d.boq_coverage} ({d.boq_lines_covered})")
		ea, eb = (frappe.get_doc("Busduct Enquiry", X[k]) for k in ("ea", "eb"))
		ok(ea.boq_coverage == "Full BOQ" and ea.boq_lines_covered == "3 of 3", f"A {ea.boq_coverage} {ea.boq_lines_covered}")
		ok(eb.boq_coverage == "Partial BOQ" and eb.boq_lines_covered == "2 of 3", f"B {eb.boq_coverage} {eb.boq_lines_covered}")
		ok(ea.design_revision == 0 and ea.revision_status == "Current", ea.revision_status)
		ec = frappe.get_doc({"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad", "busduct_project": X.bp,
			"party_type": "OEM / Panel Builder", "customer_name": f"Cubicle Panels {TAG}", "clearance_required": 0,
			"items": [{"product_type": "Busbars", "quantity": 4, "uom": "Nos"}]}).insert()
		ok(ec.boq_coverage == "Not from BOQ", ec.boq_coverage)
		X.ec = ec.name
		return "; ".join(out) + f"; {ec.name} {ec.boq_coverage}"

	check("9.2 enquiries for the full BOQ, part of the BOQ, and outside the BOQ", boq_enquiries, SALES_USER)

	def boq_quotes():
		out = []
		for key in ("ea", "eb"):
			create_customer(X[key])
			q = frappe.get_doc("Quotation", make_quotation(X[key]))
			ok([r.boq_ref for r in q.items] == [r.boq_ref for r in frappe.get_doc("Busduct Enquiry", X[key]).items], "BOQ refs on lines")
			q.submit()
			X["q" + key] = q.name
			out.append(f"{q.name} Rev {q.quotation_revision} {q.net_total}")
		return ", ".join(out)

	check("9.3 offers to both parties at design Rev. 0", boq_quotes, SALES_MANAGER)

	def design_change():
		p = frappe.get_doc("Busduct Project", X.bp)
		rows = {r.boq_ref: r for r in p.boq_items}
		rows["B-01"].quantity = 150
		rows["B-02"].line_status = "Deleted"
		p.append("boq_items", {"boq_ref": "B-04", "product_type": "Resin Cast Busduct", "rating_amp": 1600, "quantity": 60, "uom": "Mtr"})
		p.save()
		ok({r.boq_ref: r.pending_change for r in p.boq_items} == {"B-01": "Changed", "B-02": "Deleted", "B-03": None, "B-04": "Added"},
			{r.boq_ref: r.pending_change for r in p.boq_items})
		m = p.record_design_change("Client revised SLD: main run longer, 2500 A run dropped, rising main added", "SLD Rev B")
		ok(m["revision"] == 1 and set(m["affected"]) == {X.ea, X.eb}, m)
		ea, eb = (frappe.get_doc("Busduct Enquiry", X[k]) for k in ("ea", "eb"))
		ok(ea.design_revision == 0 and "B-01, B-02" in ea.revision_status, ea.revision_status)
		ok(eb.design_revision == 0 and "B-01" in eb.revision_status and "B-02" not in eb.revision_status, eb.revision_status)
		ok(ea.quotation == X.qea and eb.quotation == X.qeb, "offers unchanged")
		ok(frappe.get_doc("Busduct Enquiry", X.ec).revision_status == "Current", "enquiry outside the BOQ untouched")
		ok(ea.boq_coverage == "Full BOQ" and ea.boq_lines_covered == "3 of 3", f"A judged on its own Rev. 0 BOQ: {ea.boq_lines_covered}")
		return f"Rev 1: {', '.join(m['changed'])}; A: {ea.revision_status}; B: {eb.revision_status}"

	check("9.4 design change recorded as project Rev. 1; parties stay on their offers and are flagged", design_change, SALES_USER)

	def remove_used_line():
		p = frappe.get_doc("Busduct Project", X.bp)
		p.boq_items = [r for r in p.boq_items if r.boq_ref != "B-03"]
		p.save()

	expect_error("9.5 removing a BOQ line that enquiries use is blocked (mark it Deleted instead)", remove_used_line, "Deleted", SALES_USER)

	def revision_request():
		eb = frappe.get_doc("Busduct Enquiry", X.eb)
		m = eb.log_revision_request("Design Change", "Asked for revised offer per SLD Rev B", "Site Engineer", 1)
		eb.reload()
		b01 = [r for r in eb.items if r.boq_ref == "B-01"][0]
		ok(flt(b01.quantity) == 150 and b01.boq_revision == 1 and eb.design_revision == 1, f"{b01.quantity} {b01.boq_revision}")
		ok(eb.revision_status == "Revision requested" and eb.revision_requests[-1].status == "Open", eb.revision_status)
		ok(eb.boq_coverage == "Partial BOQ" and eb.boq_lines_covered == "2 of 3", f"B on the Rev. 1 BOQ: {eb.boq_lines_covered}")
		ea = frappe.get_doc("Busduct Enquiry", X.ea)
		ok(flt([r for r in ea.items if r.boq_ref == "B-01"][0].quantity) == 120 and ea.design_revision == 0, "A untouched")
		return f"B lines updated: {m['updated']}; A stays at Rev 0"

	check("9.6 only party B asks for a revision: B moves to design Rev. 1, A stays on its old revision", revision_request, SALES_USER)

	def revised_quote():
		q = frappe.get_doc("Quotation", make_quotation(X.eb))
		ok(q.previous_quotation == X.qeb and q.quotation_revision == 1 and q.design_revision == 1,
			f"{q.previous_quotation} {q.quotation_revision} {q.design_revision}")
		ok(flt([r for r in q.items if r.boq_ref == "B-01"][0].qty) == 150, "revised quantity quoted")
		q.submit()
		eb = frappe.get_doc("Busduct Enquiry", X.eb)
		req = eb.revision_requests[-1]
		ok(eb.quotation == q.name and eb.quotation_revision == 1, f"{eb.quotation} {eb.quotation_revision}")
		ok(req.status == "Offer Revised" and req.revised_quotation == q.name and eb.revision_status == "Current",
			f"{req.status} {eb.revision_status}")
		ea = frappe.get_doc("Busduct Enquiry", X.ea)
		ok(ea.quotation == X.qea and ea.quotation_revision == 0, "A still on Rev 0")
		cov = __import__("entraco_crm.entraco_crm.doctype.busduct_project.busduct_project", fromlist=["x"]).boq_coverage(
			frappe.get_doc("Busduct Project", X.bp))
		by = {e.name: e for e in cov["enquiries"]}
		ok(by[X.eb].design_revision == 1 and by[X.ea].design_revision == 0, "coverage matrix revisions")
		from entraco_crm.enquiry_management.report.project_enquiry_summary.project_enquiry_summary import execute as summary

		rows = {r["name"]: r for r in summary({"busduct_project": X.bp})[1]}
		ok(rows[X.ea]["revision_status"].startswith("Design Rev. 1") and rows[X.eb]["design_revision"] == 1, "summary report")
		return f"{q.name} Rev 1 (revision of {X.qeb}); request closed; A remains on {X.qea} Rev 0"

	check("9.7 revised quotation to B is Rev. 1 of its offer and closes the request; A keeps Rev. 0", revised_quote, SALES_MANAGER)

	# ---------------------------------------------------------------- 10. multi-currency enquiry and exchange gain / loss
	FX = {-20: 83.0, -10: 84.0, -5: 84.5, -2: 85.0, 0: 86.0}

	def fx_setup():
		for days, rate in FX.items():
			key = {"from_currency": "USD", "to_currency": "INR", "date": add_days(nowdate(), days)}
			name = frappe.db.get_value("Currency Exchange", key)
			if name:
				frappe.db.set_value("Currency Exchange", name, "exchange_rate", rate)
			else:
				frappe.get_doc({"doctype": "Currency Exchange", **key, "exchange_rate": rate, "for_selling": 1, "for_buying": 1}).insert()
		abbr = frappe.db.get_value("Company", company, "abbr")
		X.usd_debtors = frappe.db.get_value("Account", {"account_name": "Debtors USD", "company": company})
		if not X.usd_debtors:
			parent = frappe.db.get_value("Account", {"company": company, "account_type": "Receivable", "is_group": 0}, "parent_account")
			X.usd_debtors = frappe.get_doc({"doctype": "Account", "account_name": "Debtors USD", "company": company,
				"parent_account": parent, "account_type": "Receivable", "account_currency": "USD"}).insert().name
		d = frappe.get_doc({"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad", "busduct_project": X.project,
			"party_type": "EPC / MEP Contractor", "customer_name": f"Gulf Power Contracting {TAG}", "contact_person": "Omar",
			"clearance_required": 0, "currency": "USD",
			"items": [{"product_type": "Tap-off Box", "rating_amp": 400, "quantity": 10, "uom": "Nos", "estimated_rate": 500}]}).insert()
		ok(flt(d.conversion_rate) == 86 and flt(d.estimated_value) == 5000, f"valued at today's rate: {d.conversion_rate}")
		customer = create_customer(d.name)
		c = frappe.get_doc("Customer", customer)
		c.default_currency = "USD"
		c.append("accounts", {"company": company, "account": X.usd_debtors})
		c.save()
		X.fx_enq, X.fx_customer, X.abbr = d.name, customer, abbr
		return f"{d.name} USD 5,000 at today's 86.00 = INR {flt(d.estimated_value) * flt(d.conversion_rate):,.0f}"

	check("10.1 enquiry in USD: valued at today's exchange rate until quoted (rates and USD receivable set up by accounts)", fx_setup)

	def fx_quote():
		q = frappe.get_doc("Quotation", make_quotation(X.fx_enq))
		q.transaction_date = add_days(nowdate(), -20)
		q.valid_till = add_days(nowdate(), 30)
		q.conversion_rate = 83
		q.plc_conversion_rate = 83
		q.save()
		q.submit()
		e = frappe.get_doc("Busduct Enquiry", X.fx_enq)
		ok(q.currency == "USD" and flt(e.offer_value) == 5000 and flt(e.conversion_rate) == 83 and flt(e.offer_value_inr) == 415000,
			f"{e.offer_value} {e.conversion_rate} {e.offer_value_inr}")
		ok(flt(e.current_exchange_rate) == 86 and flt(e.fx_gain_loss_today) == 15000, f"open offer at 86: {e.fx_gain_loss_today}")
		X.fx_q = q.name
		return f"{q.name}: USD 5,000 at 83.00 = INR 4,15,000; at today's 86.00 the open offer is worth INR 15,000 more"

	check("10.2 USD quotation at the quote-date rate; open offer re-valued at today's rate", fx_quote, SALES_MANAGER)

	def fx_order():
		name = make_order_acknowledgement(X.fx_enq, f"PO/{TAG}/USD", add_days(nowdate(), -10), add_days(nowdate(), 40))
		_review_and_submit(name)
		so = frappe.get_doc("Sales Order", make_sales_order(name))
		so.transaction_date = add_days(nowdate(), -10)
		so.conversion_rate = so.plc_conversion_rate = 84
		for row in so.items:
			row.delivery_date = add_days(nowdate(), 40)
		so.save()
		so.submit()
		e = frappe.get_doc("Busduct Enquiry", X.fx_enq)
		ok(flt(e.order_value_fc) == 5000 and flt(e.order_exchange_rate) == 84 and flt(e.order_value) == 420000, "order values")
		ok(flt(e.fx_gain_loss_order) == 5000 and flt(e.fx_gain_loss_today) == 10000, f"{e.fx_gain_loss_order} {e.fx_gain_loss_today}")
		X.fx_so = so.name
		return f"{so.name} at 84.00: gain quote to order 5,000 x (84 - 83) = INR 5,000; unbilled at today's 86 = INR 10,000"

	check("10.3 order at a different rate: gain from quote to order on the enquiry", fx_order, SALES_MANAGER)

	def fx_invoice_payment():
		from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
		from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

		si = make_sales_invoice(X.fx_so)
		si.set_posting_time = 1
		si.posting_date = add_days(nowdate(), -5)
		si.due_date = add_days(nowdate(), 25)
		si.conversion_rate = 84.5
		si.debit_to = X.usd_debtors
		for row in si.items:
			row.qty = 6
		si.insert()
		si.submit()
		pe = get_payment_entry("Sales Invoice", si.name, party_amount=2000)
		pe.posting_date = add_days(nowdate(), -2)
		pe.source_exchange_rate = 85
		pe.paid_amount = 2000
		pe.received_amount = 170000
		pe.base_received_amount = 170000
		pe.references[0].allocated_amount = 2000
		pe.reference_no, pe.reference_date = f"SWIFT-{TAG}", pe.posting_date
		pe.insert()
		pe.submit()
		ok(round(flt(pe.references[0].exchange_gain_loss), 2) == 1000, f"payment gain {pe.references[0].exchange_gain_loss}")
		from entraco_crm.order_booking.report.exchange_gain_or_loss.exchange_gain_or_loss import execute as fx_report

		rows = {r.enquiry: r for r in fx_report({"company": company, "as_on_date": nowdate()})[1]}
		r = rows[X.fx_enq]
		got = {k: round(flt(r.get(k)), 2) for k in ("gain_quote_to_order", "gain_order_to_invoice", "realised_on_payment",
			"unrealised", "total")}
		ok(got == {"gain_quote_to_order": 5000, "gain_order_to_invoice": 1500, "realised_on_payment": 1000, "unrealised": 5500,
			"total": 13000}, got)
		X.fx_si, X.fx_pe = si.name, pe.name
		return (f"{si.name} USD 3,000 at 84.50 (+1,500 vs order rate); {pe.name} USD 2,000 at 85.00 (+1,000 realised); "
			"open: USD 2,000 unbilled + USD 1,000 unpaid at 86.00 (+5,500 unrealised); net INR 13,000")

	check("10.4 invoice and payment at their own rates: Exchange Gain or Loss report, stage by stage", fx_invoice_payment,
		"Administrator")

	def fx_switch():
		from entraco_crm.enquiry_management.report.enquiry_conversion_summary.enquiry_conversion_summary import execute as conv
		from entraco_crm.enquiry_management.report.project_enquiry_summary.project_enquiry_summary import execute as proj
		from entraco_crm.order_booking.report.po_register.po_register import execute as po

		base = {"company": company, "from_date": add_days(nowdate(), -30), "to_date": nowdate()}
		po_base = {r["sales_order"]: r for r in po(base)[1] if not r.get("is_total_row")}[X.fx_so]
		po_fc = {r["sales_order"]: r for r in po({**base, "amount_in": "Quoted Currency"})[1] if not r.get("is_total_row")}[X.fx_so]
		ok(flt(po_base["order_value"]) == 420000 and po_fc["order_value"] == 5000 and po_fc["currency"] == "USD", "PO register switch")
		cols = {c["fieldname"]: c for c in po({**base, "amount_in": "Quoted Currency"})[0]}
		ok(cols["order_value"]["options"] == "currency", cols["order_value"])
		groups = conv({**base, "amount_in": "Quoted Currency", "group_by": "Sales Office"})[1]
		usd = [g for g in groups if g.currency == "USD"]
		ok(usd and flt(usd[0].won_value) >= 5000 and flt(usd[0].won_value) % 5000 == 0, f"USD line in conversion summary {[(g.group, g.currency, g.won_value) for g in groups]}")
		ok(all(g.currency == "INR" for g in conv({**base, "group_by": "Sales Office"})[1]), "base: one INR line per group")
		totals = [g for g in groups if g.get("is_total_row")]
		ok({t.currency for t in totals} >= {"INR", "USD"}, "quoted currency: a total per currency, never added together")
		row = {r["name"]: r for r in proj({"busduct_project": X.project, "amount_in": "Quoted Currency"})[1]}[X.fx_enq]
		ok(row["currency"] == "USD" and flt(row["offer_value_inr"]) == 5000, row)
		return "PO Register, Enquiry Conversion Summary and Project Enquiry Summary in USD or INR"

	check("10.5 reports switch between quoted currency and base INR", fx_switch, SALES_MANAGER)

	def fx_metal():
		d = frappe.get_doc({"doctype": "Busduct Enquiry", "company": company, "sales_office": "Ahmedabad", "busduct_project": X.project,
			"party_type": "EPC / MEP Contractor", "customer": X.fx_customer, "customer_name": frappe.db.get_value("Customer",
			X.fx_customer, "customer_name"), "clearance_required": 0, "currency": "USD", "items": [
				{"product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "quantity": 20, "uom": "Mtr",
					"metal_kg_per_unit": 38, "conversion_value_per_unit": 210}]}).insert()
		q = frappe.get_doc("Quotation", make_quotation(d.name))
		row = q.items[0]
		inr = sum(flt(c.cost_per_unit) for c in q.material_content if c.line_key == row.line_key)
		ok(abs(flt(row.metal_cost_per_unit) * flt(q.conversion_rate) - inr) < 1, f"{row.metal_cost_per_unit} x {q.conversion_rate} vs {inr}")
		ok(abs(flt(row.price_list_rate) - (flt(row.metal_cost_per_unit) + 210)) < 0.02, "USD list price = material in USD + conversion")
		frappe.delete_doc("Quotation", q.name)
		return f"INR {inr:,.0f}/m of material at {q.conversion_rate} = USD {row.metal_cost_per_unit}/m + USD 210 conversion"

	check("10.6 index-linked line in a USD quotation: INR index rates carried at the quotation's exchange rate", fx_metal,
		SALES_MANAGER)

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
