"""Demo data for Entraco BKS Busduct Pvt Ltd: a company, masters and the whole enquiry-to-order flow, ready to show.

Run on a DEMO site (never on the live site):

    bench --site <demo-site> execute entraco_crm.demo.loader.load

To give the demo users a password so you can log in as them:

    bench --site <demo-site> execute entraco_crm.demo.loader.load --kwargs "{'password': '<a password>'}"

It is safe to run again: every record is looked up by a fixed key first (project name, the enquiry's
"DEMO-.." customer reference, item code, rate date) and only what is missing is created. Each enquiry's
story is saved on its own, so one failure does not stop the rest; the summary at the end lists what was done.
Dates are relative to the day you run it, so the reports always show the last four months.

The parties, consultants, people and projects are fictional.
"""

import math
import traceback

import frappe
from frappe.utils import add_days, cint, flt, getdate, nowdate

COMPANY = "Entraco BKS Busduct Pvt Ltd"
ABBR = "EBB"
GSTIN = "27AACCE0896P1Z1"

SALES_EXEC = "demo.sales@example.com"
SALES_EXEC_2 = "demo.sales2@example.com"
SALES_MANAGER = "demo.salesmanager@example.com"
DESIGN = "demo.design@example.com"
USERS = [
	(SALES_EXEC, "Rohan", "Kulkarni", ["Sales User"]),
	(SALES_EXEC_2, "Neha", "Shah", ["Sales User"]),
	(SALES_MANAGER, "Anil", "Deshmukh", ["Sales User", "Sales Manager"]),
	(DESIGN, "Sneha", "Joshi", ["CRM Design Engineer"]),
]

HISTORY_DAYS = 125

# material rates (INR per kg) from about four months ago to today; a small weekly ripple is added
MATERIAL_RATES = {
	"Copper": (842, 905, "MCX", 3),
	"Aluminium": (244, 262, "MCX", 3),
	"Tin": (2810, 3040, "LME", 3),
	"Steel - CRCA Sheet": (72, 80, "JPC (Steel)", 7),
	"Steel - GI Sheet": (78, 86, "JPC (Steel)", 7),
	"Epoxy Powder Coating": (385, 402, "Supplier Quote", 15),
	"Aluminium Alloy Extrusion": (298, 316, "Supplier Quote", 15),
}
# published indices, a value on the 1st of each month
PUBLISHED = {
	"IEEMA Copper Wire Bars": (812000, 879000),
	"IEEMA Aluminium EC Ingots": (238000, 254000),
	"IEEMA CRCA Sheet": (68500, 74200),
	"WPI All Commodities": (152.1, 155.4),
	"CPI-IW All India": (141.2, 144.0),
}
FX = {"USD": (83.10, 86.00), "EUR": (89.40, 92.60), "AED": (22.62, 23.41)}

LOG = []


def load(password=None):
	"""Create (or complete) the Entraco BKS demo data on this site."""
	frappe.set_user("Administrator")
	LOG.clear()
	company = step("Company, address and fiscal year", ensure_company)
	if not company:
		return report()
	ctx = frappe._dict(company=company, password=password)
	step("Demo users and CRM settings", lambda: users_and_settings(ctx))
	step("Index rates (materials, IEEMA / WPI / CPI) and exchange rates", rates)
	validity = relax_rate_validity()
	try:
		step("Items, index materials, raw materials and standard BOMs", lambda: items_and_boms(ctx))
		step("Consultants, competitors and client projects (with a project BOQ)", lambda: projects(ctx))
		for ref, title, fn in STORIES:
			story(ctx, ref, title, fn)
		step("Raw-material purchase order with index variance", lambda: purchase(ctx))
	finally:
		restore_rate_validity(validity)
	return report()


# ------------------------------------------------------------------ helpers
def step(title, fn):
	try:
		out = fn()
		frappe.db.commit()
		LOG.append(("OK", title, out if isinstance(out, str) else ""))
		return out
	except Exception as e:  # noqa: BLE001 - one failed story must not stop the others; it is reported
		frappe.db.rollback()
		LOG.append(("FAILED", title, f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1200:]}"))
		return None
	finally:
		frappe.set_user("Administrator")
		frappe.clear_messages()


def story(ctx, ref, title, fn):
	existing = frappe.db.get_value("Busduct Enquiry", {"customer_reference": ref})
	if existing:
		LOG.append(("SKIP", f"{ref} {title}", f"already loaded as {existing}"))
		return
	step(f"{ref} {title}", lambda: fn(ctx, ref))


def report():
	frappe.set_user("Administrator")
	ok = sum(1 for r in LOG if r[0] != "FAILED")
	print(f"\n{'=' * 72}\nEntraco BKS demo data: {ok}/{len(LOG)} steps done\n{'=' * 72}")
	for status, title, out in LOG:
		print(f"[{status}] {title}" + (f"\n        {out}" if out else ""))
	counts = {dt: frappe.db.count(dt) for dt in ("Busduct Project", "Busduct Enquiry", "Quotation", "Order Acknowledgement",
		"Sales Order", "Price Index Rate", "Currency Exchange")}
	print("\nOn the site now: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
	return {"done": ok, "steps": len(LOG), "failed": [r[1] for r in LOG if r[0] == "FAILED"]}


def d(days_ago):
	return getdate(add_days(nowdate(), -days_ago))


def curve(start, end, days_ago, ripple=0.012):
	"""Value on a date: a straight trend from start (HISTORY_DAYS ago) to end (today) with a gentle ripple."""
	t = 1 - days_ago / HISTORY_DAYS
	value = start + (end - start) * t
	if days_ago:
		value *= 1 + ripple * math.sin(days_ago / 6.0)
	return value


def fx(currency, on):
	start, end = FX[currency]
	return round(curve(start, end, max(0, (getdate(nowdate()) - getdate(on)).days), 0.004), 2)


def leaf(doctype, preferred=None):
	if preferred and frappe.db.exists(doctype, preferred) and not frappe.db.get_value(doctype, preferred, "is_group"):
		return preferred
	return frappe.get_all(doctype, filters={"is_group": 0}, order_by="lft", limit=1, pluck="name")[0]


def get_or_create(doctype, filters, values):
	name = frappe.db.get_value(doctype, filters)
	if name:
		return name
	return frappe.get_doc({"doctype": doctype, **filters, **values}).insert(ignore_permissions=True).name


# ------------------------------------------------------------------ company
def ensure_company():
	if not frappe.db.exists("Company", COMPANY):
		if not frappe.get_all("Company", limit=1):
			from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

			today = getdate(nowdate())
			start = today.year if today.month >= 4 else today.year - 1
			setup_complete({
				"language": "English", "country": "India", "timezone": "Asia/Kolkata", "currency": "INR",
				"company_name": COMPANY, "company_abbr": ABBR, "chart_of_accounts": "Standard",
				"fy_start_date": f"{start}-04-01", "fy_end_date": f"{start + 1}-03-31", "setup_demo": 0,
			})
			frappe.set_user("Administrator")
		else:
			frappe.get_doc({"doctype": "Company", "company_name": COMPANY, "abbr": ABBR, "country": "India",
				"default_currency": "INR", "create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard"}).insert(ignore_permissions=True)
	if frappe.get_meta("Company").has_field("gstin") and not frappe.db.get_value("Company", COMPANY, "gstin"):
		try:
			frappe.db.set_value("Company", COMPANY, "gstin", GSTIN)
		except Exception:  # noqa: BLE001 - the GSTIN is kept on the company address anyway
			frappe.clear_messages()
	if not frappe.db.exists("Address", {"address_title": COMPANY, "is_your_company_address": 1}):
		address = frappe.get_doc({"doctype": "Address", "address_title": COMPANY, "address_type": "Billing",
			"address_line1": "A-36/B, NICE Area", "address_line2": "MIDC Satpur", "city": "Nashik", "state": "Maharashtra",
			"pincode": "422007", "country": "India", "is_your_company_address": 1, "is_primary_address": 1,
			"links": [{"link_doctype": "Company", "link_name": COMPANY}]})
		meta = frappe.get_meta("Address")
		if meta.has_field("gstin"):
			address.gstin = GSTIN
		if meta.has_field("gst_category"):
			address.gst_category = "Registered Regular"
		address.insert(ignore_permissions=True)
	return COMPANY


# ------------------------------------------------------------------ users and settings
def users_and_settings(ctx):
	from frappe.utils.password import update_password

	for email, first, last, roles in USERS:
		if not frappe.db.exists("User", email):
			u = frappe.get_doc({"doctype": "User", "email": email, "first_name": first, "last_name": last,
				"send_welcome_email": 0, "user_type": "System User"})
			u.insert(ignore_permissions=True)
			u.add_roles(*roles)
		if ctx.password:
			update_password(email, ctx.password)
	for office in frappe.get_all("Sales Office", pluck="name"):
		frappe.db.set_value("Sales Office", office, {"company": ctx.company, "sales_manager": SALES_MANAGER})
	s = frappe.get_single("Entraco CRM Settings")
	s.default_company = ctx.company
	s.default_sales_office = "Nashik HO"
	s.default_clearance_user = DESIGN
	s.duplicate_check = "Warn"
	s.require_order_acknowledgement = 1
	s.save(ignore_permissions=True)
	frappe.local.entraco_crm_settings = None
	return f"{len(USERS)} users (sales x2, sales manager, design engineer)" + ("" if ctx.password else "; no password set")


# ------------------------------------------------------------------ rates
def rates():
	n = 0
	for material, (start, end, source, every) in MATERIAL_RATES.items():
		if not frappe.db.exists("Price Index", material):
			continue
		for days in range(HISTORY_DAYS, -1, -every):
			n += _rate(material, d(days), round(curve(start, end, days), 2 if end < 1000 else 0), source)
		n += _rate(material, d(0), end, source)
	months = []
	cursor = getdate(add_days(nowdate(), -HISTORY_DAYS - 60)).replace(day=1)
	while cursor <= getdate(nowdate()):
		months.append(cursor)
		cursor = getdate(add_days(cursor, 32)).replace(day=1)
	for index, (start, end) in PUBLISHED.items():
		if not frappe.db.exists("Price Index", index):
			continue
		source = frappe.db.get_value("Price Index", index, "default_source") or "IEEMA"
		for m in months:
			days = max(0, (getdate(nowdate()) - m).days)
			n += _rate(index, m, round(curve(start, end, min(days, HISTORY_DAYS), 0.004), 1), source)
	for currency in FX:
		if not frappe.db.exists("Currency", currency):
			continue
		frappe.db.set_value("Currency", currency, "enabled", 1)
		for days in range(HISTORY_DAYS, -1, -5):
			n += _fx(currency, d(days))
		n += _fx(currency, d(0))
	return f"{n} rates added"


def _rate(material, on, rate, source):
	key = {"material": material, "rate_date": on, "source": source}
	if frappe.db.exists("Price Index Rate", key):
		return 0
	frappe.get_doc({"doctype": "Price Index Rate", **key, "rate": rate, "reference": "Demo data"}).insert(ignore_permissions=True)
	return 1


def _fx(currency, on):
	key = {"from_currency": currency, "to_currency": "INR", "date": on}
	if frappe.db.exists("Currency Exchange", key):
		return 0
	frappe.get_doc({"doctype": "Currency Exchange", **key, "exchange_rate": fx(currency, on), "for_selling": 1,
		"for_buying": 1}).insert(ignore_permissions=True)
	return 1


def relax_rate_validity():
	"""Back-dated demo quotations are priced on the rates of their own date; the submit check compares those with
	today, so the validity is lifted while loading and put back afterwards."""
	saved = {}
	for name, days in frappe.get_all("Price Index", fields=["name", "rate_validity_days"], as_list=True):
		saved[name] = days
		frappe.db.set_value("Price Index", name, "rate_validity_days", 3650, update_modified=False)
		frappe.clear_document_cache("Price Index", name)
	saved["__settings__"] = frappe.db.get_single_value("Entraco CRM Settings", "metal_rate_validity_days")
	frappe.db.set_single_value("Entraco CRM Settings", "metal_rate_validity_days", 3650)
	frappe.local.entraco_crm_settings = None
	frappe.db.commit()
	return saved


def restore_rate_validity(saved):
	for name, days in saved.items():
		if name == "__settings__":
			frappe.db.set_single_value("Entraco CRM Settings", "metal_rate_validity_days", days)
		else:
			frappe.db.set_value("Price Index", name, "rate_validity_days", days, update_modified=False)
			frappe.clear_document_cache("Price Index", name)
	frappe.local.entraco_crm_settings = None
	frappe.db.commit()


# ------------------------------------------------------------------ items and BOMs
RAW_MATERIALS = [
	# code, name, uom, price index, valuation rate
	("RM-CU-STRIP", "Copper Strip ETP 100 x 6 mm", "Kg", "Copper", 900),
	("RM-AL-STRIP", "Aluminium Strip EC 100 x 10 mm", "Kg", "Aluminium", 260),
	("RM-CRCA-1.6", "CRCA Sheet 1.6 mm", "Kg", "Steel - CRCA Sheet", 80),
	("RM-EPOXY", "Epoxy Insulation Powder", "Kg", "Epoxy Powder Coating", 400),
	("RM-TIN", "Tin for Joint Plating", "Kg", "Tin", 3000),
	("RM-BOLT-M12", "Joint Bolt Set M12 (HT)", "Nos", None, 45),
]
FINISHED = [
	# code, name, BOM per 10 m: (raw material, qty)
	("BD-SW-4000-CU", "Sandwich Busduct 4000 A Cu 3P+N+E (per m)",
		[("RM-CU-STRIP", 400), ("RM-CRCA-1.6", 120), ("RM-EPOXY", 5), ("RM-TIN", 0.5), ("RM-BOLT-M12", 40)]),
	("BD-SW-2500-AL", "Sandwich Busduct 2500 A Al 3P+N+E (per m)",
		[("RM-AL-STRIP", 140), ("RM-CRCA-1.6", 110), ("RM-EPOXY", 4.5), ("RM-TIN", 0.4), ("RM-BOLT-M12", 40)]),
]


def items_and_boms(ctx):
	from entraco_crm.enquiry_management.api import default_busduct_item

	item = frappe.get_doc("Item", default_busduct_item())
	if not item.get("index_materials"):
		for material, qty in (("Copper", 40), ("Steel - CRCA Sheet", 12), ("Epoxy Powder Coating", 0.5), ("Tin", 0.05)):
			item.append("index_materials", {"material": material, "qty_per_unit": qty})
		item.save(ignore_permissions=True)
	rm_group = leaf("Item Group", "Raw Material")
	fg_group = leaf("Item Group", "Products")
	uom_m = "Meter" if frappe.db.exists("UOM", "Meter") else "Nos"
	for code, name, uom, index, rate in RAW_MATERIALS:
		if not frappe.db.exists("Item", code):
			frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": rm_group, "stock_uom": uom,
				"is_stock_item": 1, "is_purchase_item": 1, "valuation_rate": rate, "purchase_price_index": index,
				"index_uom_factor": 1 if index else 0}).insert(ignore_permissions=True)
	boms = []
	for code, name, lines in FINISHED:
		if not frappe.db.exists("Item", code):
			frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": name, "item_group": fg_group, "stock_uom": uom_m,
				"is_stock_item": 1, "include_item_in_manufacturing": 1}).insert(ignore_permissions=True)
		bom = frappe.db.get_value("BOM", {"item": code, "docstatus": 1, "is_default": 1})
		if not bom:
			rates_ = {r[0]: r[4] for r in RAW_MATERIALS}
			doc = frappe.get_doc({"doctype": "BOM", "item": code, "company": ctx.company, "quantity": 10,
				"rm_cost_as_per": "Valuation Rate", "is_default": 1, "is_active": 1,
				"items": [{"item_code": c, "qty": q, "rate": rates_[c]} for c, q in lines]})
			doc.insert(ignore_permissions=True)
			doc.submit()
			bom = doc.name
		boms.append(bom)
	return "BUSDUCT-ETO with index materials; " + ", ".join(boms)


def bom_of(code):
	return frappe.db.get_value("BOM", {"item": code, "docstatus": 1, "is_default": 1})


# ------------------------------------------------------------------ masters and projects
CONSULTANTS = [
	("Spectrum MEP Consultants", "Mumbai", "Kiran Rao", 1),
	("Axis Building Services Design", "Pune", "Meera Iyer", 1),
	("Meridian Engineering Consultants", "Kolkata", "Arindam Sen", 0),
	("Gulf Engineering Consultancy", "Dubai", "Faisal Ahmed", 1),
]
COMPETITORS = ["Voltway Busbar Systems", "PowerRail Busways", "Trunkline Electricals"]

PROJECTS = [
	# key, name, end client, sector, location, state, country, consultant, status, make approval, est qty, value, months
	("DC", "Nashik Hyperscale Data Centre - Phase 1", "Godavari Cloud Infra Pvt Ltd", "Data Centre", "Ambad, Nashik", "Maharashtra",
		"India", "Spectrum MEP Consultants", "Tendering", "Make Approved", 420, 38000000, 2),
	("METRO", "Pune Metro Line 4 - Depot and OCC", "Pune Metro Rail Project", "Metro / Railways", "Hinjewadi, Pune", "Maharashtra",
		"India", "Axis Building Services Design", "Under Execution", "Make Approved", 260, 21000000, 0),
	("PHARMA", "Aurangabad Oral Solid Dosage Plant", "Shendra Lifesciences Ltd", "Industrial", "Shendra MIDC, Aurangabad",
		"Maharashtra", "India", "Axis Building Services Design", "Design / Planning", "Approval Awaited", 180, 12500000, 1),
	("TOWER", "Thane Commercial Tower T2", "Skyline Realty Developers", "IT Park / Commercial", "Ghodbunder Road, Thane",
		"Maharashtra", "India", "Spectrum MEP Consultants", "Tendering", "Make Approved", 340, 26000000, 2),
	("DUBAI", "Al Noor Hospital Extension, Dubai", "Al Noor Healthcare LLC", "Hospital", "Dubai", "", "United Arab Emirates",
		"Gulf Engineering Consultancy", "Under Execution", "Make Approved", 90, 9000000, 0),
	("AIRPORT", "Kolkata Airport Integrated Terminal Annexe", "Eastern Airports Authority", "Airport", "Dum Dum, Kolkata",
		"West Bengal", "India", "Meridian Engineering Consultants", "Tendering", "Make Not Approved", 300, 22000000, 3),
	("MUSCAT", "Muscat Desalination Plant Expansion", "Sohar Water Utilities SAOC", "Power and Utilities", "Muscat", "", "Oman",
		"Gulf Engineering Consultancy", "Tendering", "Approval Awaited", 150, 14000000, 2),
]

DC_BOQ = [
	{"boq_ref": "B-01", "product_type": "Sandwich Busduct", "rating_amp": 4000, "conductor": "Copper", "voltage": "LV (415 V)",
		"ip_rating": "IP55", "configuration": "3P+N+E", "quantity": 160, "uom": "Mtr", "metal_kg_per_unit": 38},
	{"boq_ref": "B-02", "product_type": "Sandwich Busduct", "rating_amp": 2500, "conductor": "Aluminium", "voltage": "LV (415 V)",
		"ip_rating": "IP55", "configuration": "3P+N+E", "quantity": 90, "uom": "Mtr", "metal_kg_per_unit": 14},
	{"boq_ref": "B-03", "product_type": "Tap-off Box", "rating_amp": 400, "quantity": 24, "uom": "Nos"},
	{"boq_ref": "B-04", "product_type": "Sandwich Busduct", "rating_amp": 1600, "conductor": "Copper", "voltage": "LV (415 V)",
		"ip_rating": "IP55", "configuration": "3P+N+E", "quantity": 70, "uom": "Mtr", "metal_kg_per_unit": 16},
]


def projects(ctx):
	for name, city, contact, approved in CONSULTANTS:
		get_or_create("Consultant", {"consultant_name": name}, {"city": city, "contact_person": contact,
			"entraco_make_approved": approved})
	for name in COMPETITORS:
		get_or_create("Competitor", {"competitor_name": name}, {})
	# a product added by the sales team from an enquiry line (Busduct Type is open to new values)
	get_or_create("Busduct Type", {"busduct_type_name": "Flanged End"}, {"register_column": "Others", "enabled": 1})
	made = []
	for key, name, client, sector, location, state, country, consultant, status, approval, qty, value, months in PROJECTS:
		if frappe.db.exists("Busduct Project", {"project_name": name}):
			continue
		p = frappe.get_doc({"doctype": "Busduct Project", "project_name": name, "end_client": client, "sector": sector,
			"location": location, "state": state, "country": country, "consultant": consultant, "project_status": status,
			"make_approval_status": approval, "estimated_busduct_qty": qty, "estimated_value": value,
			"expected_order_date": add_days(nowdate(), 30 * months + 15), "company": ctx.company,
			"main_contractor": "", "boq_items": DC_BOQ if key == "DC" else []})
		p.insert(ignore_permissions=True)
		made.append(p.name)
	return f"{len(made)} projects added" if made else "projects already there"


def project(key):
	name = next(p[1] for p in PROJECTS if p[0] == key)
	return frappe.db.get_value("Busduct Project", {"project_name": name})


# ------------------------------------------------------------------ flow helpers
def enquiry(ctx, ref, key, office, party, party_type, items, days_ago, owner=SALES_EXEC, **kw):
	doc = frappe.get_doc({
		"doctype": "Busduct Enquiry", "company": ctx.company, "sales_office": office, "busduct_project": project(key),
		"enquiry_date": d(days_ago), "customer_reference": ref, "party_type": party_type, "customer_name": party,
		"enquiry_owner": owner, "follow_up_by": owner, "enquiry_source": kw.pop("source", "Email"),
		"expected_finalisation_date": kw.pop("finalise", add_days(nowdate(), 45)), "probability": kw.pop("probability", 50),
		"items": items, **kw,
	})
	doc.insert(ignore_permissions=True)
	return doc


def customer_for(enquiry_name, currency=None, pv_formula=None, account=None):
	from entraco_crm.enquiry_management.api import create_customer

	name = create_customer(enquiry_name)
	c = frappe.get_doc("Customer", name)
	if currency:
		c.default_currency = currency
	if pv_formula:
		c.pv_formula = pv_formula
	if account and not any(a.company == COMPANY for a in c.accounts):
		c.append("accounts", {"company": COMPANY, "account": account})
	c.save(ignore_permissions=True)
	return name


def quote(enquiry_name, days_ago, submit=True, discount=0, rate_factor=1.0):
	"""Quotation from the enquiry, dated days_ago and priced on the index and exchange rates of that day."""
	from entraco_crm.enquiry_management.api import make_quotation

	q = frappe.get_doc("Quotation", make_quotation(enquiry_name))
	on = d(days_ago)
	q.transaction_date = on
	q.valid_till = add_days(on, 90)
	if q.get("metal_rate_date"):
		q.metal_rate_date = on
		q.set("material_basis", [])
	if q.currency and q.currency != "INR":
		q.conversion_rate = q.plc_conversion_rate = fx(q.currency, on)
	q.payment_terms_template = None
	for row in q.items:
		if rate_factor != 1 and not row.get("metal_linked"):
			row.rate = row.price_list_rate = flt(row.rate) * rate_factor
		if discount:
			row.discount_percentage = discount
	q.save(ignore_permissions=True)
	if submit:
		q.submit()
	return q


def follow_ups(enquiry_name, rows):
	e = frappe.get_doc("Busduct Enquiry", enquiry_name)
	for days_ago, mode, text, next_in in rows:
		e.append("follow_ups", {"follow_up_date": d(days_ago), "mode": mode, "discussion": text,
			"next_follow_up_date": add_days(nowdate(), next_in) if next_in is not None else None, "followed_up_by": e.enquiry_owner})
	e.save(ignore_permissions=True)


def order(enquiry_name, po_no, po_days_ago, so_days_ago=None, delivery_in=60):
	"""PO received: order acknowledgement reviewed and approved by the sales manager, then (optionally) the sales order."""
	from entraco_crm.order_booking.api import make_order_acknowledgement, make_sales_order

	oa = frappe.get_doc("Order Acknowledgement", make_order_acknowledgement(enquiry_name, po_no, d(po_days_ago),
		add_days(nowdate(), delivery_in)))
	for f in ("technical_review", "commercial_review", "payment_terms_review", "delivery_review"):
		oa.set(f, 1)
	oa.save(ignore_permissions=True)
	oa.submit()
	if so_days_ago is None:
		return oa, None
	so = frappe.get_doc("Sales Order", make_sales_order(oa.name))
	so.transaction_date = d(so_days_ago)
	if so.currency and so.currency != "INR":
		so.conversion_rate = so.plc_conversion_rate = fx(so.currency, so.transaction_date)
	so.delivery_date = add_days(nowdate(), delivery_in)
	for row in so.items:
		row.delivery_date = so.delivery_date
	so.save(ignore_permissions=True)
	so.submit()
	frappe.db.set_value("Busduct Enquiry", enquiry_name, "actual_finalisation_date", so.transaction_date)
	return oa, so


def lose(enquiry_name, days_ago, reason, competitor, price, remarks):
	e = frappe.get_doc("Busduct Enquiry", enquiry_name)
	e.mark_lost(reason, competitor, price, remarks)
	frappe.db.set_value("Busduct Enquiry", enquiry_name, {"lost_date": d(days_ago), "actual_finalisation_date": d(days_ago)})


def line(product, amp, qty, conductor=None, rate=0, kg=0, conversion=0, uom="Mtr", **kw):
	row = {"product_type": product, "rating_amp": amp, "quantity": qty, "uom": uom, "estimated_rate": rate}
	if conductor:
		row.update(conductor=conductor, voltage="LV (415 V)", ip_rating=kw.pop("ip", "IP55"), configuration="3P+N+E",
			metal_kg_per_unit=kg, conversion_value_per_unit=conversion)
	row.update(kw)
	return row


# ------------------------------------------------------------------ the stories
def dc_full_boq(ctx, ref):
	"""Data centre: contractor A enquires for the full project BOQ, is quoted at design Rev 0 and stays there."""
	p = frappe.get_doc("Busduct Project", project("DC"))
	rows = []
	for b in p.boq_items:
		if b.line_status == "Deleted" or cint(b.added_in_rev):
			continue
		rows.append({"boq_ref": b.boq_ref, "project_boq_row": b.name, "boq_revision": 0, "product_type": b.product_type,
			"rating_amp": b.rating_amp, "conductor": b.conductor, "voltage": b.voltage, "ip_rating": b.ip_rating,
			"configuration": b.configuration, "quantity": b.quantity, "uom": b.uom, "metal_kg_per_unit": b.metal_kg_per_unit,
			"estimated_rate": 0 if b.conductor else 38500,
			"conversion_value_per_unit": {"Copper": 18000 if b.rating_amp >= 4000 else 9500, "Aluminium": 9000}.get(b.conductor, 0)})
	e = enquiry(ctx, ref, "DC", "Nashik HO", "Sahyadri MEP Contractors Pvt Ltd", "EPC / MEP Contractor", rows, 58,
		contact_person="Prakash Bhosale", mobile_no="9800010001", email_id="prakash.bhosale@example.com", city="Nashik",
		clearance_required=0, priority="High", probability=60, finalise=add_days(nowdate(), 40))
	customer_for(e.name)
	q = quote(e.name, 50)
	follow_ups(e.name, [(44, "Call", "Discussed offer; client checking IP rating with consultant", None),
		(30, "Meeting", "Techno-commercial meeting at site office; awaiting design freeze", 3)])
	return f"{e.name} Full BOQ, {q.name} at design Rev 0"


def dc_partial_boq(ctx, ref):
	"""Data centre: contractor B enquires for part of the BOQ; after the design change only B asks for a revision."""
	p = frappe.get_doc("Busduct Project", project("DC"))
	boq = {b.boq_ref: b for b in p.boq_items}
	rows = []
	for refno in ("B-01", "B-03"):
		b = boq[refno]
		rows.append({"boq_ref": refno, "project_boq_row": b.name, "boq_revision": 0, "product_type": b.product_type,
			"rating_amp": b.rating_amp, "conductor": b.conductor, "voltage": b.voltage, "ip_rating": b.ip_rating,
			"configuration": b.configuration, "quantity": b.quantity, "uom": b.uom, "metal_kg_per_unit": b.metal_kg_per_unit,
			"estimated_rate": 0 if b.conductor else 38500, "conversion_value_per_unit": 18000 if b.conductor else 0})
	e = enquiry(ctx, ref, "DC", "Nashik HO", "Deccan Electricals", "Electrical Contractor", rows, 55,
		contact_person="Sunil Pawar", mobile_no="9800010002", email_id="sunil.pawar@example.com", city="Pune",
		clearance_required=0, probability=50, finalise=add_days(nowdate(), 50))
	customer_for(e.name)
	q0 = quote(e.name, 48)
	# client's design change, recorded once on the project as Rev 1
	p.reload()
	if not cint(p.design_revision):
		rows_ = {r.boq_ref: r for r in p.boq_items}
		rows_["B-01"].quantity = 185
		rows_["B-02"].line_status = "Deleted"
		p.append("boq_items", {"boq_ref": "B-05", "product_type": "Sandwich Busduct", "rating_amp": 5000, "conductor": "Copper",
			"voltage": "LV (415 V)", "ip_rating": "IP55", "configuration": "3P+N+E", "quantity": 40, "uom": "Mtr",
			"metal_kg_per_unit": 48})
		p.save(ignore_permissions=True)
		p.record_design_change("Client revised SLD: main riser longer, 2500 A Al run dropped, 5000 A transformer link added",
			"SLD Rev B", d(25))
	e.reload()
	e.log_revision_request("Design Change", "Asked for revised offer as per SLD Rev B", "Sunil Pawar", 1)
	q1 = quote(e.name, 20)
	return f"{e.name} Partial BOQ: {q0.name} Rev 0, design change to project Rev 1, revised offer {q1.name} Rev 1"


def dc_oem_clearance(ctx, ref):
	"""Data centre: an OEM's enquiry outside the BOQ, sent to design for technical clearance (open task)."""
	from entraco_crm.enquiry_management.doctype.design_input_task.design_input_task import make_design_task

	e = enquiry(ctx, ref, "DC", "Nashik HO", "Trimurti Panel Systems", "OEM / Panel Builder",
		[line("Busbars", 3200, 6, uom="Nos", rate=95000), line("Flanged End", 4000, 4, uom="Nos", rate=42000)], 6,
		contact_person="Ganesh Kale", mobile_no="9800010003", email_id="ganesh.kale@example.com", city="Nashik",
		clearance_required=1, source="OEM / Panel Builder", finalise=add_days(nowdate(), 60))
	e.forward_for_clearance(DESIGN, "Check busbar sizing against panel incomer drawing")
	make_design_task(e.name, "GA / Layout Drawing", DESIGN, add_days(nowdate(), 4), "Panel interface GA")
	return f"{e.name} under technical clearance, 2 design tasks open"


def metro_order(ctx, ref):
	"""Metro depot: straight-index PV customer; quoted, PO, OA, sales order and a part dispatch with its PV."""
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

	e = enquiry(ctx, ref, "METRO", "Thane", "Konkan Infra Projects Ltd", "EPC / MEP Contractor", [
		line("Sandwich Busduct", 2500, 140, "Copper", kg=24, conversion=12500),
		line("Sandwich Busduct", 4000, 60, "Copper", conversion=18000, bom=bom_of("BD-SW-4000-CU")),
		line("Tap-off Box", 250, 18, uom="Nos", rate=32000),
	], 100, contact_person="Vikram Joshi", mobile_no="9800010004", email_id="vikram.joshi@example.com", city="Pune",
		clearance_required=1, priority="High", probability=80, finalise=d(65))
	e.forward_for_clearance(DESIGN, "Depot layout, check tap-off positions")
	frappe.set_user(DESIGN)
	frappe.get_doc("Busduct Enquiry", e.name).mark_cleared("Cleared; 2500 A Cu sandwich for depot, 4000 A for OCC")
	frappe.set_user("Administrator")
	frappe.db.set_value("Busduct Enquiry", e.name, {"forwarded_on": d(98), "cleared_on": d(95), "days_for_clearance": 3})
	from entraco_crm.enquiry_management.api import make_data_sheet

	make_data_sheet(e.name)
	customer_for(e.name, pv_formula="Straight Index - All Materials")
	q = quote(e.name, 90)
	follow_ups(e.name, [(84, "Visit", "Met purchase head; negotiating payment terms", None),
		(75, "Email", "Client confirmed L1; PO under approval", None)])
	oa, so = order(e.name, "KIPL/PO/2026/0871", 70, 66, delivery_in=45)
	# first lot dispatched three weeks ago; copper has moved since the order
	dn = make_delivery_note(so.name)
	first = so.items[0].name
	dn.items = [r for r in dn.items if r.so_detail == first]
	dn.items[0].qty = 60
	dn.set_posting_time = 1
	dn.posting_date = d(21)
	dn.insert(ignore_permissions=True)
	dn.submit()
	return f"{e.name} order received: {q.name} -> {oa.name} -> {so.name}; {dn.name} 60 m dispatched (PV)"


def metro_lost(ctx, ref):
	"""Metro depot: an OEM's enquiry lost to a competitor on price."""
	e = enquiry(ctx, ref, "METRO", "Thane", "Shivam Switchgear Pvt Ltd", "OEM / Panel Builder",
		[line("Sandwich Busduct", 1600, 45, "Aluminium", kg=9, conversion=6500), line("Tap-off Box", 160, 10, uom="Nos", rate=24000)],
		95, contact_person="Rakesh More", mobile_no="9800010005", email_id="rakesh.more@example.com", city="Pune",
		clearance_required=0, source="OEM / Panel Builder", probability=30, finalise=d(60), mep_contractor="Konkan Infra Projects Ltd")
	customer_for(e.name)
	q = quote(e.name, 88)
	lose(e.name, 62, "Price Higher than Competitor", "Voltway Busbar Systems", 1650000, "L1 lower by about 7%")
	return f"{e.name} quoted {q.name}, lost to Voltway Busbar Systems"


def pharma_po(ctx, ref):
	"""Pharma plant: quoted, PO received and the order acknowledgement approved; sales order still to be made."""
	e = enquiry(ctx, ref, "PHARMA", "Nashik HO", "Godavari Electrical Works", "Electrical Contractor", [
		line("Sandwich Busduct", 2000, 85, "Copper", kg=19, conversion=11000),
		line("Lighting Bus Trunking", 63, 240, rate=2800),
	], 45, contact_person="Amol Shinde", mobile_no="9800010006", email_id="amol.shinde@example.com", city="Aurangabad",
		clearance_required=0, probability=90, finalise=d(5))
	customer_for(e.name)
	q = quote(e.name, 38)
	follow_ups(e.name, [(30, "Call", "Client asked for delivery in 6 weeks; confirmed", None)])
	oa, _so = order(e.name, "GEW/PO/1123", 6, delivery_in=50)
	return f"{e.name} PO received: {q.name} -> {oa.name} approved (sales order pending)"


def pharma_cleared(ctx, ref):
	"""Pharma plant: technically cleared with its data sheet; offer being prepared."""
	from entraco_crm.enquiry_management.api import make_data_sheet

	e = enquiry(ctx, ref, "PHARMA", "Nashik HO", "Ajanta Engineering Services", "EPC / MEP Contractor",
		[line("Sandwich Busduct", 3200, 70, "Copper", kg=30, conversion=15000), line("Tap-off Box", 400, 8, uom="Nos", rate=38000)],
		12, contact_person="Nitin Patil", mobile_no="9800010007", email_id="nitin.patil@example.com", city="Aurangabad",
		clearance_required=1, finalise=add_days(nowdate(), 35))
	e.forward_for_clearance(DESIGN, "Check route through clean-room corridor")
	frappe.set_user(DESIGN)
	frappe.get_doc("Busduct Enquiry", e.name).mark_cleared("Cleared; IP65 needed in wash-down area")
	ds = make_data_sheet(e.name)
	frappe.set_user("Administrator")
	return f"{e.name} technically cleared, data sheet {ds}"


def tower_ieema(ctx, ref):
	"""Commercial tower: IEEMA PV customer, quoted with follow-up due today."""
	e = enquiry(ctx, ref, "TOWER", "Thane", "Vertex MEP Services LLP", "EPC / MEP Contractor", [
		line("Sandwich Busduct", 3200, 180, "Copper", kg=30, conversion=15000),
		line("Sandwich Busduct", 1250, 60, "Copper", kg=12, conversion=7000),
		line("Tap-off Box", 250, 30, uom="Nos", rate=30000),
	], 34, contact_person="Farhan Shaikh", mobile_no="9800010008", email_id="farhan.shaikh@example.com", city="Thane",
		clearance_required=0, priority="High", probability=65, finalise=add_days(nowdate(), 20))
	customer_for(e.name, pv_formula="IEEMA - Copper Busduct")
	q = quote(e.name, 27)
	follow_ups(e.name, [(20, "Meeting", "Presented IEEMA PV clause; client comparing with firm price offers", None),
		(8, "Call", "Client wants 3% off; to discuss with sales head", 0)])
	return f"{e.name} quoted {q.name} on the IEEMA PV clause; follow-up due today"


def tower_new(ctx, ref):
	"""Commercial tower: a new enquiry from a panel builder, not yet worked on."""
	e = enquiry(ctx, ref, "TOWER", "Thane", "Lotus Panel Systems", "OEM / Panel Builder",
		[line("Busbars", 2500, 4, uom="Nos", rate=88000), line("Flanged End", 2500, 4, uom="Nos", rate=36000)], 2,
		contact_person="Deepak Nair", mobile_no="9800010009", email_id="deepak.nair@example.com", city="Thane",
		clearance_required=0, source="Phone", mep_contractor="Vertex MEP Services LLP")
	return f"{e.name} open"


def tower_oa_draft(ctx, ref):
	"""Commercial tower: PO just received; order acknowledgement drafted, awaiting the contract review."""
	from entraco_crm.order_booking.api import make_order_acknowledgement

	e = enquiry(ctx, ref, "TOWER", "Thane", "Crescent Electricals", "Electrical Contractor",
		[line("Resin Cast Busduct", 1600, 40, "Copper", kg=16, conversion=14000, ip="IP68")], 30,
		contact_person="Imran Khan", mobile_no="9800010010", email_id="imran.khan@example.com", city="Mumbai",
		clearance_required=0, probability=85, finalise=add_days(nowdate(), 5))
	customer_for(e.name)
	q = quote(e.name, 22)
	oa = make_order_acknowledgement(e.name, "CE/2026/PO/078", d(1), add_days(nowdate(), 40))
	return f"{e.name} quoted {q.name}; PO received, {oa} drafted for review"


def dubai_usd(ctx, ref):
	"""Dubai hospital: USD enquiry, order, invoice and part payment, with exchange gain or loss at each stage."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

	usd_debtors = frappe.db.get_value("Account", {"account_name": "Debtors USD", "company": ctx.company})
	if not usd_debtors:
		parent = frappe.db.get_value("Account", {"company": ctx.company, "account_type": "Receivable", "is_group": 0}, "parent_account")
		usd_debtors = frappe.get_doc({"doctype": "Account", "account_name": "Debtors USD", "company": ctx.company,
			"parent_account": parent, "account_type": "Receivable", "account_currency": "USD"}).insert(ignore_permissions=True).name
	e = enquiry(ctx, ref, "DUBAI", "Ahmedabad", "Gulf Power Contracting LLC", "EPC / MEP Contractor", [
		line("Sandwich Busduct", 2500, 80, "Copper", kg=24, conversion=150),
		line("Tap-off Box", 400, 16, uom="Nos", rate=480),
	], 70, owner=SALES_EXEC_2, currency="USD", contact_person="Omar Haddad", mobile_no="971500000001",
		email_id="omar.haddad@example.com", city="Dubai", clearance_required=0, priority="High", probability=80, finalise=d(45))
	customer = customer_for(e.name, currency="USD", account=usd_debtors)
	q = quote(e.name, 62)
	_oa, so = order(e.name, "GPC/LPO/5531", 47, 45, delivery_in=30)
	si = make_sales_invoice(so.name)
	si.set_posting_time = 1
	si.posting_date = d(20)
	si.due_date = add_days(nowdate(), 40)
	si.conversion_rate = fx("USD", si.posting_date)
	si.debit_to = usd_debtors
	for row in si.items:
		row.qty = flt(row.qty) * 0.5 if row.uom in ("Meter", "Mtr") else row.qty
	si.insert(ignore_permissions=True)
	si.submit()
	paid = round(flt(si.grand_total) * 0.6, 2)
	pe = get_payment_entry("Sales Invoice", si.name, party_amount=paid)
	pe.posting_date = d(6)
	rate = fx("USD", pe.posting_date)
	pe.source_exchange_rate = rate
	pe.paid_amount = paid
	pe.received_amount = pe.base_received_amount = round(paid * rate, 2)
	pe.references[0].allocated_amount = paid
	pe.reference_no, pe.reference_date = "SWIFT-DEMO-5531", pe.posting_date
	pe.insert(ignore_permissions=True)
	pe.submit()
	return (f"{e.name} USD for {customer}: {q.name} at {q.conversion_rate}, {so.name} at {so.conversion_rate}, "
		f"{si.name} at {si.conversion_rate}, {pe.name} USD {paid:,.0f} at {rate}")


def airport_budgetary(ctx, ref):
	"""Airport: budgetary offer for aluminium busduct from the Kolkata office."""
	e = enquiry(ctx, ref, "AIRPORT", "Kolkata", "Eastern Power Engineers", "EPC / MEP Contractor", [
		line("Sandwich Busduct", 2500, 220, "Aluminium", kg=14, conversion=9000),
		line("Sandwich Busduct", 1000, 120, "Aluminium", kg=6, conversion=5000),
		line("Tap-off Box", 160, 40, uom="Nos", rate=22000),
	], 40, owner=SALES_EXEC_2, enquiry_type="Budgetary", contact_person="Sourav Das", mobile_no="9800010012",
		email_id="sourav.das@example.com", city="Kolkata", clearance_required=0, probability=30, finalise=add_days(nowdate(), 75),
		source="Consultant Reference")
	customer_for(e.name)
	q = quote(e.name, 33)
	follow_ups(e.name, [(15, "Email", "Consultant yet to approve make; sent type test certificates", 5)])
	return f"{e.name} budgetary offer {q.name}"


def airport_hold(ctx, ref):
	"""Airport: an enquiry put on hold by the client."""
	e = enquiry(ctx, ref, "AIRPORT", "Kolkata", "Hooghly Electricals", "Electrical Contractor",
		[line("Lighting Bus Trunking", 40, 600, rate=2200)], 26, owner=SALES_EXEC_2, contact_person="Partha Ghosh",
		mobile_no="9800010013", email_id="partha.ghosh@example.com", city="Kolkata", clearance_required=0, probability=20)
	e.reload()
	e.hold_status = "On Hold"
	e.remarks = "Client has put the annexe tender on hold till budget approval"
	e.save(ignore_permissions=True)
	return f"{e.name} on hold"


def airport_lost(ctx, ref):
	"""Airport: lost because the make was not approved."""
	e = enquiry(ctx, ref, "AIRPORT", "Kolkata", "Bengal Switchgear Industries", "OEM / Panel Builder",
		[line("Sandwich Busduct", 1600, 50, "Copper", kg=16, conversion=8000)], 80, owner=SALES_EXEC_2,
		contact_person="Abhijit Roy", mobile_no="9800010014", email_id="abhijit.roy@example.com", city="Kolkata",
		clearance_required=0, probability=20, finalise=d(40), source="OEM / Panel Builder")
	customer_for(e.name)
	q = quote(e.name, 72)
	lose(e.name, 41, "Make Not Approved", "PowerRail Busways", 0, "Consultant's approved make list excludes us for this package")
	return f"{e.name} quoted {q.name}, lost (make not approved)"


def muscat_eur(ctx, ref):
	"""Muscat desalination: a EUR offer to a European EPC, re-valued daily at today's rate."""
	e = enquiry(ctx, ref, "MUSCAT", "Ahmedabad", "Rhein Elektrotechnik GmbH", "EPC / MEP Contractor", [
		line("Sandwich Busduct", 3200, 110, "Copper", kg=30, conversion=170, ip="IP66"),
		line("Tap-off Box", 400, 12, uom="Nos", rate=420),
	], 36, owner=SALES_EXEC_2, currency="EUR", contact_person="Lukas Weber", mobile_no="4915100000001",
		email_id="lukas.weber@example.com", city="Duisburg", clearance_required=0, probability=45,
		finalise=add_days(nowdate(), 30), source="Website")
	customer_for(e.name, currency="EUR")
	q = quote(e.name, 28)
	return f"{e.name} EUR offer {q.name} at {q.conversion_rate}"


STORIES = [
	("DEMO-E01", "data centre: full-BOQ offer (stays on design Rev 0)", dc_full_boq),
	("DEMO-E02", "data centre: partial BOQ, design change, revised offer", dc_partial_boq),
	("DEMO-E03", "data centre: OEM enquiry under technical clearance", dc_oem_clearance),
	("DEMO-E04", "metro depot: order received, part dispatched with PV", metro_order),
	("DEMO-E05", "metro depot: lost to a competitor", metro_lost),
	("DEMO-E06", "pharma plant: PO received, OA approved", pharma_po),
	("DEMO-E07", "pharma plant: technically cleared with data sheet", pharma_cleared),
	("DEMO-E08", "commercial tower: IEEMA PV offer, follow-up due", tower_ieema),
	("DEMO-E09", "commercial tower: new enquiry", tower_new),
	("DEMO-E10", "commercial tower: PO received, OA in draft", tower_oa_draft),
	("DEMO-E11", "Dubai hospital: USD order, invoice and payment", dubai_usd),
	("DEMO-E12", "airport: budgetary aluminium offer", airport_budgetary),
	("DEMO-E13", "airport: on hold", airport_hold),
	("DEMO-E14", "airport: lost, make not approved", airport_lost),
	("DEMO-E15", "Muscat desalination: EUR offer", muscat_eur),
]


# ------------------------------------------------------------------ purchase side
def purchase(ctx):
	"""Raw-material purchase order whose rates differ from the index on the PO date (purchase-side variance)."""
	supplier = "Vidarbha Metals and Alloys"
	if frappe.db.exists("Purchase Order", {"supplier": supplier, "docstatus": 1}):
		return "already there"
	if not frappe.db.exists("Supplier", supplier):
		frappe.get_doc({"doctype": "Supplier", "supplier_name": supplier, "supplier_group": leaf("Supplier Group", "Raw Material")}
			).insert(ignore_permissions=True)
	on = d(10)
	index = {m: frappe.db.get_value("Price Index Rate", {"material": m, "rate_date": ("<=", on)}, "rate", order_by="rate_date desc")
		for m in ("Copper", "Steel - CRCA Sheet", "Epoxy Powder Coating")}
	po = frappe.get_doc({"doctype": "Purchase Order", "supplier": supplier, "company": ctx.company, "transaction_date": on,
		"schedule_date": add_days(on, 10), "items": [
			{"item_code": "RM-CU-STRIP", "qty": 2500, "rate": round(flt(index["Copper"]) * 1.045), "schedule_date": add_days(on, 10)},
			{"item_code": "RM-CRCA-1.6", "qty": 1200, "rate": round(flt(index["Steel - CRCA Sheet"]) * 0.98, 2),
				"schedule_date": add_days(on, 10)},
			{"item_code": "RM-EPOXY", "qty": 150, "rate": round(flt(index["Epoxy Powder Coating"]) * 1.01, 2),
				"schedule_date": add_days(on, 10)},
		]})
	po.insert(ignore_permissions=True)
	po.submit()
	return f"{po.name}: copper strip 4.5% above the index (alert), CRCA 2% below, epoxy 1% above"
