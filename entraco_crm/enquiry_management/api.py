"""Actions on a Busduct Enquiry that create the next document of the flow:
customer (for a new enquirer), data sheet (F-Sales-03) and quotation (F-Sales-02)."""

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from entraco_crm.utils.settings import crm_settings

DEFAULT_ITEM_CODE = "BUSDUCT-ETO"


def _enquiry(name, ptype="write"):
	doc = frappe.get_doc("Busduct Enquiry", name)
	doc.check_permission(ptype)
	return doc


def _first_leaf(doctype, preferred=None):
	if preferred and frappe.db.exists(doctype, preferred) and not frappe.db.get_value(doctype, preferred, "is_group"):
		return preferred
	leaf = frappe.get_all(doctype, filters={"is_group": 0}, order_by="lft", limit=1, pluck="name")
	return leaf[0] if leaf else frappe.get_all(doctype, order_by="lft", limit=1, pluck="name")[0]


# ------------------------------------------------------------------ customer
@frappe.whitelist()
def create_customer(enquiry):
	"""Make an ERPNext Customer (with contact and address) from the enquirer captured on the enquiry."""
	doc = _enquiry(enquiry)
	if doc.customer:
		return doc.customer
	frappe.has_permission("Customer", "create", throw=True)
	existing = frappe.db.get_value("Customer", {"customer_name": doc.customer_name})
	if existing:
		doc.db_set("customer", existing)
		return existing

	customer = frappe.get_doc({
		"doctype": "Customer",
		"customer_name": doc.customer_name,
		"customer_type": "Company",
		"customer_group": _first_leaf("Customer Group", frappe.db.get_single_value("Selling Settings", "customer_group")),
		"territory": _first_leaf("Territory", frappe.db.get_single_value("Selling Settings", "territory")),
	})
	meta = frappe.get_meta("Customer")
	if doc.gstin and meta.has_field("gstin"):
		customer.gstin = doc.gstin
	if meta.has_field("busduct_party_type"):
		customer.busduct_party_type = doc.party_type
	customer.insert()

	if doc.contact_person or doc.email_id or doc.mobile_no:
		first, _sep, last = (doc.contact_person or doc.customer_name).partition(" ")
		contact = frappe.get_doc({"doctype": "Contact", "first_name": first, "last_name": last,
			"links": [{"link_doctype": "Customer", "link_name": customer.name}]})
		if doc.email_id:
			contact.append("email_ids", {"email_id": doc.email_id, "is_primary": 1})
		if doc.mobile_no:
			contact.append("phone_nos", {"phone": doc.mobile_no, "is_primary_mobile_no": 1})
		contact.insert(ignore_permissions=True)

	if doc.address and doc.city:
		try:
			frappe.get_doc({
				"doctype": "Address",
				"address_title": doc.customer_name,
				"address_type": "Billing",
				"address_line1": doc.address.splitlines()[0][:140],
				"address_line2": " ".join(doc.address.splitlines()[1:])[:140] or None,
				"city": doc.city,
				"country": frappe.db.get_value("Busduct Project", doc.busduct_project, "country") or "India",
				"gstin": doc.gstin if frappe.get_meta("Address").has_field("gstin") else None,
				"links": [{"link_doctype": "Customer", "link_name": customer.name}],
			}).insert(ignore_permissions=True)
		except frappe.ValidationError:
			# India Compliance may need a state / pincode: the address is entered on the customer later
			frappe.clear_messages()

	doc.db_set("customer", customer.name)
	return customer.name


# ------------------------------------------------------------------ data sheet
@frappe.whitelist()
def make_data_sheet(enquiry):
	doc = _enquiry(enquiry, "read")
	first = doc.items[0] if doc.items else frappe._dict()
	rating = f" {first.rating_amp}A" if first.get("rating_amp") else ""
	ds = frappe.get_doc({
		"doctype": "Busduct Data Sheet",
		"busduct_enquiry": doc.name,
		"subject": f"{first.get('product_type') or 'Busduct'}{rating} - {doc.project_name or doc.busduct_project}"[:140],
		"product_type": first.get("product_type"),
		"conductor": first.get("conductor"),
		"rating_amp": first.get("rating_amp"),
		"operated_voltage": first.get("voltage"),
		"degree_of_protection": first.get("ip_rating"),
		"system_configuration": first.get("configuration"),
		"operated_current": f"{first.rating_amp} A" if first.get("rating_amp") else None,
		"busbar_material": first.get("conductor"),
	})
	ds.insert()
	return ds.name


# ------------------------------------------------------------------ quotation
def default_busduct_item():
	s = crm_settings()
	if s.default_busduct_item and frappe.db.exists("Item", s.default_busduct_item):
		return s.default_busduct_item
	if not frappe.db.exists("Item", DEFAULT_ITEM_CODE):
		uom = "Meter" if frappe.db.exists("UOM", "Meter") else "Nos"
		item = frappe.get_doc({
			"doctype": "Item",
			"item_code": DEFAULT_ITEM_CODE,
			"item_name": "Busduct System (engineered to order)",
			"item_group": _first_leaf("Item Group", "Products"),
			"stock_uom": uom,
			"is_stock_item": 0,
			"include_item_in_manufacturing": 0,
			"description": "Busduct system engineered to order. Line description gives product, rating and route details.",
		})
		_set_gst_details(item)
		item.insert(ignore_permissions=True)
	frappe.db.set_single_value("Entraco CRM Settings", "default_busduct_item", DEFAULT_ITEM_CODE)
	frappe.local.entraco_crm_settings = None
	return DEFAULT_ITEM_CODE


# India Compliance makes the HSN code mandatory on items: busduct (busbar trunking) systems are under 8537
DEFAULT_HSN_CODE = "85371000"


def _set_gst_details(item):
	"""HSN code and the company's GST 18% item tax template, where India Compliance is installed."""
	meta = frappe.get_meta("Item")
	if meta.has_field("gst_hsn_code") and not item.get("gst_hsn_code"):
		if not frappe.db.exists("GST HSN Code", DEFAULT_HSN_CODE):
			frappe.get_doc({"doctype": "GST HSN Code", "hsn_code": DEFAULT_HSN_CODE,
				"description": "Busbar trunking / busduct systems"}).insert(ignore_permissions=True)
		item.gst_hsn_code = DEFAULT_HSN_CODE
	if not item.get("taxes"):
		for company in frappe.get_all("Company", pluck="name"):
			abbr = frappe.get_cached_value("Company", company, "abbr")
			template = f"GST 18% - {abbr}"
			if frappe.db.exists("Item Tax Template", template):
				item.append("taxes", {"item_tax_template": template})


def _line_description(row):
	bits = [row.product_type]
	if row.rating_amp:
		bits.append(f"{row.rating_amp} A")
	if row.conductor:
		bits.append(row.conductor)
	if row.voltage:
		bits.append(row.voltage)
	if row.ip_rating:
		bits.append(row.ip_rating)
	if row.configuration:
		bits.append(row.configuration)
	text = ", ".join(b for b in bits if b)
	return f"{text}<br>{row.description}" if row.description else text


@frappe.whitelist()
def make_quotation(enquiry):
	doc = _enquiry(enquiry, "read")
	frappe.has_permission("Quotation", "create", throw=True)
	s = crm_settings()
	if doc.status in ("Lost", "Cancelled", "Regretted", "Order Received"):
		frappe.throw(_("Enquiry {0} is {1}").format(doc.name, doc.status))
	if cint(s.require_clearance_before_quotation) and cint(doc.clearance_required) and not doc.cleared_on:
		frappe.throw(_("Technical clearance is pending for enquiry {0}").format(doc.name))
	if not doc.customer:
		frappe.throw(_("Create or select the customer on the enquiry first"), title=_("Customer Missing"))

	fallback = None
	q = frappe.new_doc("Quotation")
	q.update({
		"quotation_to": "Customer",
		"party_name": doc.customer,
		"company": doc.company,
		"transaction_date": nowdate(),
		"order_type": "Sales",
		"currency": doc.currency or None,
		"busduct_enquiry": doc.name,
		"busduct_project": doc.busduct_project,
		"entraco_subject": f"Supply of busduct system for {doc.project_name or doc.busduct_project}"[:140],
		"design_revision": cint(doc.design_revision),
	})
	# a later quotation to the same party is the next revision of its offer (e.g. after it asked for a revision)
	previous = frappe.get_all("Quotation", filters={"busduct_enquiry": doc.name, "docstatus": 1},
		fields=["name", "quotation_revision"], order_by="quotation_revision desc, creation desc", limit=1)
	if previous:
		q.previous_quotation = previous[0].name
		q.quotation_revision = cint(previous[0].quotation_revision) + 1
	# a customer mapped to a PV formula is quoted on a price-variation clause with that formula
	pv_formula = frappe.db.get_value("Customer", doc.customer, "pv_formula")
	if pv_formula:
		q.update({"price_basis": "Price Variation Clause", "pv_formula": pv_formula})
	for row in doc.items:
		item_code = row.item_code or fallback or default_busduct_item()
		if not row.item_code:
			fallback = item_code
		line = {
			"item_code": item_code,
			"qty": flt(row.quantity) or 1,
			"rate": flt(row.estimated_rate),
			# the enquiry's rate is the list price of an engineered line (not a generic price list rate of the item),
			# so the quotation starts at no discount
			"price_list_rate": flt(row.estimated_rate),
			"description": _line_description(row),
			"busduct_type": row.product_type,
			"boq_ref": row.get("boq_ref"),
			"busduct_rating": f"{row.rating_amp} A" if row.rating_amp else None,
		}
		kg = flt(row.metal_kg_per_unit)
		template = frappe.get_all("Item Index Material", filters={"parent": item_code, "parenttype": "Item"},
			fields=["material", "qty_per_unit"], order_by="idx")
		if row.get("bom"):
			# a standard BOM gives the content; the enquiry's conductor kg, if given, replaces the BOM's conductor
			from entraco_crm.entraco_crm.bom_content import bom_content

			bom, _unmapped = bom_content(row.bom)
			conductors = set(frappe.get_all("Price Index", filters={"material_group": "Conductor Metal"}, pluck="name"))
			content = [(m, q) for m, q in bom.items() if not (kg and m in conductors)]
			if kg and row.conductor:
				content.insert(0, (row.conductor, kg))
			key = frappe.generate_hash(length=10)
			line.update(metal_linked=1, line_key=key, conversion_value_per_unit=flt(row.conversion_value_per_unit), rate=0,
				price_list_rate=0, content_bom=row.bom, content_bom_loaded=row.bom)
			for material, qty in content:
				q.append("material_content", {"line_key": key, "material": material, "qty_per_unit": flt(qty)})
		elif row.conductor and (kg or template):
			# index-linked line: priced from the dated index rates of its materials + conversion value (BRD SAL-03);
			# the enquiry's conductor kg overrides the item's conductor content
			key = frappe.generate_hash(length=10)
			# the line's conductor replaces the item's conductor metals: an aluminium line never carries the item's copper
			conductors = set(frappe.get_all("Price Index", filters={"material_group": "Conductor Metal"}, pluck="name"))
			if not kg:
				kg = sum(flt(t.qty_per_unit) for t in template if t.material == row.conductor)
			content = [(row.conductor, kg)] if kg else []
			content += [(t.material, t.qty_per_unit) for t in template if t.material not in conductors]
			line.update(metal_linked=1, line_key=key, conversion_value_per_unit=flt(row.conversion_value_per_unit), rate=0,
				price_list_rate=0)
			for material, qty in content:
				q.append("material_content", {"line_key": key, "material": material, "qty_per_unit": flt(qty)})
		q.append("items", line)
	if not q.items:
		q.append("items", {"item_code": default_busduct_item(), "qty": 1})
	q.insert()
	return q.name
