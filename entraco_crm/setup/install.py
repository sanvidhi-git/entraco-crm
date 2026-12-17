"""Idempotent setup: runs after install and after every migrate.

Creates the design-engineer role, custom fields that link the standard Quotation, Sales Order and
Customer to the enquiry flow, read permissions on standard doctypes, and starting masters (market
sectors, sales offices, lost-order reasons) whose values Entraco BKS can change.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ROLES = ["CRM Design Engineer"]

SECTORS = [
	"Data Centre", "IT Park / Commercial", "High-rise Residential", "Hospital", "Hospitality", "Metro / Railways", "Airport",
	"Industrial", "Power and Utilities", "Renewables / EV", "Oil and Gas", "Infrastructure", "Government / PSU", "Export",
]

# MOU 2.1: marketing and sales offices; Nashik is the head office and factories
SALES_OFFICES = [("Ahmedabad", "Gujarat"), ("Kolkata", "West Bengal"), ("Thane", "Maharashtra"), ("Nashik HO", "Maharashtra")]

LOST_REASONS = [
	"Price Higher than Competitor", "Make Not Approved", "Delivery Period Not Acceptable", "Technical Non-compliance",
	"Payment Terms Not Agreed", "Project Dropped / On Hold", "Order Placed on Competitor", "No Response from Customer",
]

def _metal_header(after, locked, tables_after="total_conversion_value"):
	"""Index-linked pricing block on Quotation (editable) and Sales Order (locked basis)."""
	basis = " (basis)" if locked else ""
	return [
		{"fieldname": "metal_pricing_section", "fieldtype": "Section Break", "label": "Index-linked Pricing", "insert_after": after,
			"collapsible": 1, "collapsible_depends_on": "eval:doc.total_metal_value"},
		{"fieldname": "price_basis", "fieldtype": "Select", "label": "Price Basis", "insert_after": "metal_pricing_section",
			"options": "Firm\nPrice Variation Clause", "default": "Firm", "allow_on_submit": 0},
		*_pv_fields("price_basis", locked),
		{"fieldname": "metal_rate_date", "fieldtype": "Date", "label": "Index Pricing Date" + basis, "insert_after": "pv_threshold_pct",
			"read_only": 1, "no_copy": 0},
		{"fieldname": "metal_pricing_column", "fieldtype": "Column Break", "insert_after": "metal_rate_date"},
		{"fieldname": "total_metal_value", "fieldtype": "Currency", "label": "Indexed Material Value", "options": "currency",
			"insert_after": "metal_pricing_column", "read_only": 1},
		{"fieldname": "total_conversion_value", "fieldtype": "Currency", "label": "Conversion Value", "options": "currency",
			"insert_after": "total_metal_value", "read_only": 1},
		{"fieldname": "material_tables_section", "fieldtype": "Section Break", "label": "", "insert_after": tables_after,
			"depends_on": "eval:(doc.items || []).some((r) => r.metal_linked) || doc.price_basis=='Price Variation Clause'"},
		{"fieldname": "material_basis", "fieldtype": "Table", "label": "Material Basis Rates" + basis, "options": "Indexed Material Basis",
			"insert_after": "material_tables_section", "read_only": 1 if locked else 0,
			"description": "" if locked else "Filled on save from Price Index Rate as on the pricing date. Use Refresh Index Rates to re-price."},
		{"fieldname": "pv_components", "fieldtype": "Table", "label": "PV Indices (frozen base values)", "options": "PV Component Basis",
			"insert_after": "material_basis", "read_only": 1, "depends_on": "eval:doc.price_basis=='Price Variation Clause'"},
		{"fieldname": "material_content", "fieldtype": "Table", "label": "Indexed Material Content (per unit of each line)",
			"options": "Indexed Material Content", "insert_after": "pv_components", "read_only": 1 if locked else 0,
			"description": "" if locked else "Filled from the item's Index Materials when a line is marked index-linked. Edit quantities or add materials (give the line no.)."},
	]


def _pv_fields(after, locked):
	"""The customer's PV formula, frozen on the document (method, limits, IEEMA base values)."""
	pv = "eval:doc.price_basis=='Price Variation Clause'"
	return [
		{"fieldname": "pv_formula", "fieldtype": "Link", "label": "PV Formula", "options": "PV Formula", "insert_after": after,
			"depends_on": pv, "read_only": 1 if locked else 0,
			"description": "" if locked else "From the customer (or the default in Entraco CRM Settings); base values are frozen on save."},
		{"fieldname": "pv_method", "fieldtype": "Data", "label": "PV Method", "insert_after": "pv_formula", "read_only": 1,
			"depends_on": pv},
		{"fieldname": "pv_fixed_pct", "fieldtype": "Percent", "label": "PV Fixed Portion (%)", "insert_after": "pv_method",
			"read_only": 1, "depends_on": "eval:doc.pv_method=='IEEMA'"},
		{"fieldname": "pv_reference_lag_days", "fieldtype": "Int", "label": "PV Reference: Days Before Dispatch",
			"insert_after": "pv_fixed_pct", "read_only": 1, "depends_on": pv},
		{"fieldname": "pv_ceiling_pct", "fieldtype": "Percent", "label": "PV Ceiling (%)", "insert_after": "pv_reference_lag_days",
			"read_only": 1, "depends_on": pv},
		{"fieldname": "pv_threshold_pct", "fieldtype": "Percent", "label": "PV Threshold (%)", "insert_after": "pv_ceiling_pct",
			"read_only": 1, "depends_on": pv},
	]


def _metal_item(after, locked):
	return [
		{"fieldname": "metal_linked", "fieldtype": "Check", "label": "Index-linked Price", "insert_after": after, "read_only": locked,
			"in_list_view": 0},
		{"fieldname": "conversion_value_per_unit", "fieldtype": "Currency", "label": "Conversion Value / Unit", "options": "currency",
			"insert_after": "metal_linked", "depends_on": "metal_linked", "read_only": locked},
		{"fieldname": "content_bom", "fieldtype": "Link", "label": "Material Content from BOM", "options": "BOM",
			"insert_after": "conversion_value_per_unit", "depends_on": "metal_linked", "read_only": locked,
			"description": "" if locked else "Raw materials of this BOM, summed by price index, give the line's content per unit"},
		{"fieldname": "content_bom_loaded", "fieldtype": "Data", "label": "Content Loaded from BOM", "insert_after": "content_bom",
			"read_only": 1, "hidden": 1, "no_copy": 0},
		{"fieldname": "metal_cost_per_unit", "fieldtype": "Currency", "label": "Indexed Material Cost / Unit", "options": "currency",
			"insert_after": "content_bom_loaded", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "floor_rate", "fieldtype": "Currency", "label": "Floor Rate", "options": "currency",
			"insert_after": "metal_cost_per_unit", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "metal_value", "fieldtype": "Currency", "label": "Indexed Material Value", "options": "currency",
			"insert_after": "floor_rate", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "line_key", "fieldtype": "Data", "label": "Index Line Key", "insert_after": "metal_value", "read_only": 1,
			"hidden": 1},
	]


# busduct types (Enquiry Register column); Entraco adds more from the enquiry line
BUSDUCT_TYPES = [
	("Sandwich Busduct", "Sandwich Busduct"), ("Resin Cast Busduct", "Resin Cast Busduct"), ("Combined Busduct", "Combined Busduct"),
	("Lighting Bus Trunking", "Lighting Bus Trunking"), ("Busbars", "Busbars"), ("Isolated Phase Busduct", "Others"),
	("Tap-off Box", "Others"), ("Others", "Others"),
]


def seed_busduct_types():
	"""The fixed product options of the first version become Busduct Type records, with any other value already used."""
	used = set()
	for doctype in ("Busduct Enquiry Item", "Busduct Data Sheet"):
		if frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, "product_type"):
			used |= {v for v in frappe.get_all(doctype, distinct=True, pluck="product_type") if v}
	for name, column in BUSDUCT_TYPES + [(v, "Others") for v in sorted(used)]:
		if not frappe.db.exists("Busduct Type", name):
			frappe.get_doc({"doctype": "Busduct Type", "busduct_type_name": name, "register_column": column,
				"enabled": 1}).insert(ignore_permissions=True)


# fields of the copper / aluminium-only version, removed on migrate
OBSOLETE_FIELDS = {
	"Quotation": ["copper_rate", "aluminium_rate", "total_copper_kg", "total_aluminium_kg"],
	"Sales Order": ["copper_rate", "aluminium_rate", "total_copper_kg", "total_aluminium_kg"],
	"Quotation Item": ["metal", "metal_kg_per_unit", "metal_rate", "total_metal_kg"],
	"Sales Order Item": ["metal", "metal_kg_per_unit", "metal_rate", "total_metal_kg"],
	"Item": ["copper_kg_per_unit", "aluminium_kg_per_unit", "metal_column"],
}

# metals and critical materials of a busduct whose prices move with an index; Entraco can add more
INDEX_MATERIALS = [
	# name, group, default source, validity days, description
	("Copper", "Conductor Metal", "MCX", 7, "ETP / EC grade copper for conductors and flexibles"),
	("Aluminium", "Conductor Metal", "MCX", 7, "EC grade aluminium (E91E / 6101) for conductors"),
	("Tin", "Plating / Alloying Metal", "LME", 7, "Tin plating of joints and conductor ends"),
	("Silver", "Plating / Alloying Metal", "MCX", 7, "Silver plating of joint contact surfaces"),
	("Nickel", "Plating / Alloying Metal", "LME", 7, "Nickel plating"),
	("Zinc", "Plating / Alloying Metal", "LME", 15, "Galvanising of steel parts"),
	("Brass", "Plating / Alloying Metal", "Supplier Quote", 15, "Terminals, joint hardware"),
	("Aluminium Alloy Extrusion", "Structural Metal", "Supplier Quote", 30, "Housing / enclosure extrusions"),
	("Steel - CRCA Sheet", "Structural Metal", "JPC (Steel)", 30, "Enclosure and tap-off box sheet"),
	("Steel - GI Sheet", "Structural Metal", "JPC (Steel)", 30, "Galvanised enclosure sheet"),
	("Steel - HR / MS Sections", "Structural Metal", "JPC (Steel)", 30, "Supports, hangers, channels"),
	("Stainless Steel", "Structural Metal", "Supplier Quote", 30, "SS enclosures and fasteners"),
	("Epoxy Powder Coating", "Insulation and Polymer", "Supplier Quote", 90, "Epoxy insulation / powder coating of conductors and enclosures"),
	("Polyester Film (Mylar)", "Insulation and Polymer", "Supplier Quote", 90, "Conductor insulation film"),
	("Aramid Paper (Nomex)", "Insulation and Polymer", "Supplier Quote", 90, "Class H insulation"),
	("PVC / Heat Shrink Sleeve", "Insulation and Polymer", "Supplier Quote", 90, "Conductor sleeving"),
	("FRP / SMC / DMC Insulators", "Insulation and Polymer", "Supplier Quote", 90, "Insulating supports and spacers"),
]

# published indices used in PV formulas (values entered monthly from the publication)
PUBLISHED_INDICES = [
	("IEEMA Copper Wire Bars", "Conductor Metal", "IEEMA", "IEEMA basic price of copper wire bars (Rs / tonne)"),
	("IEEMA Aluminium EC Ingots", "Conductor Metal", "IEEMA", "IEEMA basic price of EC grade aluminium ingots (Rs / tonne)"),
	("IEEMA CRCA Sheet", "Structural Metal", "IEEMA", "IEEMA basic price of CRCA sheet (Rs / tonne)"),
	("WPI All Commodities", "Economic / Labour Index", "Office of Economic Adviser (WPI)", "Wholesale Price Index, all commodities"),
	("CPI-IW All India", "Economic / Labour Index", "Labour Bureau (CPI-IW)", "Consumer Price Index for Industrial Workers (labour)"),
]

# starting PV formulas; the IEEMA weights are placeholders until Entraco confirms its clause
PV_FORMULAS = [
	{"formula_name": "Straight Index - All Materials", "method": "Straight Index", "components": [],
		"remarks": "Each covered material: content in the dispatched qty x (index rate on dispatch date - basis rate)."},
	{"formula_name": "IEEMA - Copper Busduct", "method": "IEEMA", "base_lag_days": 30, "reference_lag_days": 30,
		"components": [("IEEMA Copper Wire Bars", 50), ("IEEMA CRCA Sheet", 10), ("WPI All Commodities", 15), ("CPI-IW All India", 10)],
		"remarks": "IEEMA-type formula. Weights to be confirmed by Entraco (placeholder)."},
	{"formula_name": "IEEMA - Aluminium Busduct", "method": "IEEMA", "base_lag_days": 30, "reference_lag_days": 30,
		"components": [("IEEMA Aluminium EC Ingots", 40), ("IEEMA CRCA Sheet", 12), ("WPI All Commodities", 18), ("CPI-IW All India", 12)],
		"remarks": "IEEMA-type formula. Weights to be confirmed by Entraco (placeholder)."},
]


# discount approval limits (SAL-08), below the additional discount
DISCOUNT_FIELDS = [
	{"fieldname": "discount_approval_section", "fieldtype": "Section Break", "label": "Discount Approval",
		"insert_after": "referral_sales_partner", "collapsible": 1, "collapsible_depends_on": "eval:doc.discount_approval_required"},
	{"fieldname": "max_discount_pct", "fieldtype": "Percent", "label": "Highest Discount (%)", "insert_after": "discount_approval_section",
		"read_only": 1, "no_copy": 1, "description": "Highest line discount on the list / index price, or the overall discount if higher"},
	{"fieldname": "discount_approval_required", "fieldtype": "Check", "label": "Above Owner's Discount Limit",
		"insert_after": "max_discount_pct", "read_only": 1, "no_copy": 1},
	{"fieldname": "discount_approval_column", "fieldtype": "Column Break", "insert_after": "discount_approval_required"},
	{"fieldname": "discount_approved_by", "fieldtype": "Link", "label": "Discount Approved By", "options": "User",
		"insert_after": "discount_approval_column", "read_only": 1, "no_copy": 1},
	{"fieldname": "discount_approved_pct", "fieldtype": "Percent", "label": "Approved Discount (%)", "insert_after": "discount_approved_by",
		"read_only": 1, "no_copy": 1},
	{"fieldname": "discount_approval_remarks", "fieldtype": "Small Text", "label": "Approval Remarks",
		"insert_after": "discount_approved_pct", "read_only": 1, "no_copy": 1},
]


def _purchase_variance_fields():
	"""Purchase-side variance against the index (PUR-03) on purchase order, receipt and invoice lines."""
	dep = "eval:doc.price_index"
	return [
		{"fieldname": "index_variance_section", "fieldtype": "Section Break", "label": "Index Variance", "insert_after": "base_net_amount",
			"collapsible": 1, "depends_on": dep},
		{"fieldname": "price_index", "fieldtype": "Link", "label": "Price Index", "options": "Price Index",
			"insert_after": "index_variance_section", "read_only": 1, "no_copy": 0},
		{"fieldname": "index_rate", "fieldtype": "Currency", "label": "Index Rate / Stock Unit (company currency)",
			"insert_after": "price_index", "read_only": 1, "depends_on": dep},
		{"fieldname": "index_rate_date", "fieldtype": "Date", "label": "Index Rate Date", "insert_after": "index_rate", "read_only": 1,
			"depends_on": dep},
		{"fieldname": "index_variance_column", "fieldtype": "Column Break", "insert_after": "index_rate_date"},
		{"fieldname": "purchase_rate_stock_uom", "fieldtype": "Currency", "label": "Purchase Rate / Stock Unit (company currency)",
			"insert_after": "index_variance_column", "read_only": 1, "depends_on": dep},
		{"fieldname": "index_variance_pct", "fieldtype": "Percent", "label": "Variance vs Index (%)",
			"insert_after": "purchase_rate_stock_uom", "read_only": 1, "depends_on": dep},
		{"fieldname": "index_variance_amount", "fieldtype": "Currency", "label": "Variance Amount (company currency)",
			"insert_after": "index_variance_pct", "read_only": 1, "depends_on": dep},
	]


CUSTOM_FIELDS = {
	"Quotation": [
		{"fieldname": "busduct_section", "fieldtype": "Section Break", "label": "Busduct Enquiry", "insert_after": "order_type",
			"collapsible": 0},
		{"fieldname": "busduct_enquiry", "fieldtype": "Link", "label": "Busduct Enquiry", "options": "Busduct Enquiry",
			"insert_after": "busduct_section", "in_standard_filter": 1, "search_index": 1, "no_copy": 0},
		{"fieldname": "busduct_project", "fieldtype": "Link", "label": "Project (Client)", "options": "Busduct Project",
			"insert_after": "busduct_enquiry", "read_only": 1, "in_standard_filter": 1},
		{"fieldname": "busduct_column", "fieldtype": "Column Break", "insert_after": "busduct_project"},
		{"fieldname": "entraco_subject", "fieldtype": "Data", "label": "Subject", "insert_after": "busduct_column"},
		{"fieldname": "quotation_revision", "fieldtype": "Int", "label": "Rev.", "insert_after": "entraco_subject",
			"read_only": 1, "no_copy": 1, "default": "0"},
		{"fieldname": "previous_quotation", "fieldtype": "Link", "label": "Revision Of", "options": "Quotation",
			"insert_after": "quotation_revision", "read_only": 1, "no_copy": 1,
			"description": "The earlier offer to the same party that this revision replaces"},
		{"fieldname": "design_revision", "fieldtype": "Int", "label": "Project Design Rev.", "insert_after": "previous_quotation",
			"read_only": 1, "no_copy": 1},
		*_metal_header("design_revision", locked=False, tables_after="floor_approved_value"),
		{"fieldname": "below_floor", "fieldtype": "Check", "label": "Below Floor Price", "insert_after": "total_conversion_value",
			"read_only": 1, "no_copy": 1},
		{"fieldname": "below_floor_rows", "fieldtype": "Data", "label": "Rows Below Floor", "insert_after": "below_floor",
			"read_only": 1, "no_copy": 1, "depends_on": "below_floor"},
		{"fieldname": "floor_approved_by", "fieldtype": "Link", "label": "Below-floor Approved By", "options": "User",
			"insert_after": "below_floor_rows", "read_only": 1, "no_copy": 1, "depends_on": "below_floor"},
		{"fieldname": "floor_approved_value", "fieldtype": "Currency", "label": "Approved at Net Total", "options": "currency",
			"insert_after": "floor_approved_by", "read_only": 1, "no_copy": 1, "hidden": 1},
		*DISCOUNT_FIELDS,
	],
	"Quotation Item": [
		{"fieldname": "busduct_type", "fieldtype": "Link", "label": "Busduct Type", "options": "Busduct Type", "insert_after": "item_name",
			"in_standard_filter": 1, "in_list_view": 1, "columns": 2},
		{"fieldname": "boq_ref", "fieldtype": "Data", "label": "BOQ Ref.", "insert_after": "busduct_type", "read_only": 1},
		{"fieldname": "busduct_rating", "fieldtype": "Data", "label": "Type / Rating", "insert_after": "busduct_type"},
		{"fieldname": "dimensions", "fieldtype": "Data", "label": "Dimensions", "insert_after": "busduct_rating"},
		*_metal_item("dimensions", locked=0),
	],
	"Sales Order": [
		{"fieldname": "busduct_section", "fieldtype": "Section Break", "label": "Busduct Enquiry", "insert_after": "order_type",
			"collapsible": 1},
		{"fieldname": "busduct_enquiry", "fieldtype": "Link", "label": "Busduct Enquiry", "options": "Busduct Enquiry",
			"insert_after": "busduct_section", "read_only": 1, "in_standard_filter": 1, "search_index": 1},
		{"fieldname": "busduct_project", "fieldtype": "Link", "label": "Project (Client)", "options": "Busduct Project",
			"insert_after": "busduct_enquiry", "read_only": 1, "in_standard_filter": 1},
		{"fieldname": "busduct_column", "fieldtype": "Column Break", "insert_after": "busduct_project"},
		{"fieldname": "order_acknowledgement", "fieldtype": "Link", "label": "Order Acknowledgement",
			"options": "Order Acknowledgement", "insert_after": "busduct_column", "read_only": 1, "no_copy": 1},
		{"fieldname": "job_no", "fieldtype": "Data", "label": "Job No.", "insert_after": "order_acknowledgement",
			"read_only": 1, "no_copy": 1, "in_standard_filter": 1},
		*_metal_header("job_no", locked=True),
	],
	"Sales Order Item": [
		{"fieldname": "busduct_type", "fieldtype": "Link", "label": "Busduct Type", "options": "Busduct Type", "insert_after": "item_name",
			"in_standard_filter": 1, "in_list_view": 1, "columns": 2},
		{"fieldname": "busduct_rating", "fieldtype": "Data", "label": "Type / Rating", "insert_after": "busduct_type", "read_only": 1},
		*_metal_item("busduct_rating", locked=1),
	],
	"Item": [
		{"fieldname": "metal_section", "fieldtype": "Section Break", "label": "Index Materials (content per stock unit)",
			"insert_after": "description", "collapsible": 1},
		{"fieldname": "index_materials", "fieldtype": "Table", "label": "Index Materials", "options": "Item Index Material",
			"insert_after": "metal_section",
			"description": "Metals and critical materials in one unit of this item. An index-linked quotation line is priced from these."},
		{"fieldname": "purchase_price_index", "fieldtype": "Link", "label": "Purchase Price Index (raw material)", "options": "Price Index",
			"insert_after": "index_materials",
			"description": "For a bought-in raw material (copper strip, aluminium busbar, CRCA sheet, ...): purchase rates are compared with this index"},
		{"fieldname": "index_uom_factor", "fieldtype": "Float", "label": "Index Units per Stock Unit", "insert_after": "purchase_price_index",
			"default": "1", "depends_on": "purchase_price_index",
			"description": "e.g. 1 when both are kg; 0.001 if the stock unit is kg and the index is per tonne"},
	],
	"Purchase Order Item": _purchase_variance_fields(),
	"Purchase Receipt Item": _purchase_variance_fields(),
	"Purchase Invoice Item": _purchase_variance_fields(),
	"Customer": [
		{"fieldname": "busduct_party_type", "fieldtype": "Select", "label": "Busduct Party Type",
			"options": "\nEPC / MEP Contractor\nElectrical Contractor\nOEM / Panel Builder\nEnd Client\nConsultant\nTrader / Dealer\nOther",
			"insert_after": "customer_type"},
		{"fieldname": "pv_formula", "fieldtype": "Link", "label": "PV Formula (price variation)", "options": "PV Formula",
			"insert_after": "busduct_party_type",
			"description": "Quotations for this customer are made on a price-variation clause with this formula (IEEMA or straight index)"},
	],
}

# read access on standard doctypes the design engineer looks at
STANDARD_PERMISSIONS = {
	"Customer": {"CRM Design Engineer": ("read",)},
	"Quotation": {"CRM Design Engineer": ("read",)},
	"Item": {"CRM Design Engineer": ("read",)},
	# standard BOMs give the material content of quotation lines
	"BOM": {"Sales User": ("read",), "Sales Manager": ("read",), "CRM Design Engineer": ("read",)},
}


def after_install():
	setup()
	seed_once()


def after_migrate():
	setup()


def setup():
	create_roles()
	remove_obsolete_fields()
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True, update=True)
	grant_standard_permissions()
	seed_masters()
	seed_settings()
	# this report adds its own total row (rates are averaged, not summed); a JSON sync keeps an earlier 1
	if frappe.db.exists("Report", "Purchase Index Variance"):
		frappe.db.set_value("Report", "Purchase Index Variance", "add_total_row", 0, update_modified=False)
	# these reports add their own total line(s): one in INR, or one per currency in the quoted currency
	for report in ("Enquiry Conversion Summary", "Lost Order Register", "Marketing Plan vs Achievement", "PO Register",
			"Price Variation Statement", "Exchange Gain or Loss"):
		if frappe.db.exists("Report", report):
			frappe.db.set_value("Report", report, "add_total_row", 0, update_modified=False)
	frappe.db.commit()


def remove_obsolete_fields():
	for doctype, fields in OBSOLETE_FIELDS.items():
		for fieldname in fields:
			name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname})
			if name:
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	for doctype in ("Quotation", "Sales Order", "Order Acknowledgement"):
		if frappe.db.has_column(doctype, "price_basis"):
			frappe.db.sql(f"update `tab{doctype}` set price_basis = 'Price Variation Clause' where price_basis like 'Price Variation (%%'")


def create_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def grant_standard_permissions():
	from frappe.permissions import add_permission, update_permission_property

	for doctype, roles in STANDARD_PERMISSIONS.items():
		for role, rights in roles.items():
			if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
				continue
			add_permission(doctype, role, 0)
			for right in rights:
				update_permission_property(doctype, role, 0, right, 1)


def seed_masters():
	seed_busduct_types()
	for sector in SECTORS:
		if not frappe.db.exists("Market Sector", sector):
			frappe.get_doc({"doctype": "Market Sector", "sector_name": sector}).insert(ignore_permissions=True)
	for office, state in SALES_OFFICES:
		if not frappe.db.exists("Sales Office", office):
			frappe.get_doc({"doctype": "Sales Office", "office_name": office, "state": state,
				"city": office.replace(" HO", "")}).insert(ignore_permissions=True)
	if not frappe.db.exists("UOM", "Kg"):  # ERPNext adds its UOMs in the setup wizard, after this app may be installed
		frappe.get_doc({"doctype": "UOM", "uom_name": "Kg"}).insert(ignore_permissions=True)
	for name, group, source, days, description in INDEX_MATERIALS:
		if not frappe.db.exists("Price Index", name):
			frappe.get_doc({"doctype": "Price Index", "index_name": name, "index_type": "Material Rate", "material_group": group, "uom": "Kg",
				"default_source": source, "rate_validity_days": days, "pv_applicable": 1, "enabled": 1,
				"description": description}).insert(ignore_permissions=True)
	for name, group, source, description in PUBLISHED_INDICES:
		if not frappe.db.exists("Price Index", name):
			frappe.get_doc({"doctype": "Price Index", "index_name": name, "index_type": "Published Index", "material_group": group,
				"uom": None, "default_source": source, "rate_validity_days": 45, "pv_applicable": 0, "enabled": 1,
				"description": description}).insert(ignore_permissions=True)
	for f in PV_FORMULAS:
		if not frappe.db.exists("PV Formula", f["formula_name"]):
			doc = frappe.get_doc({"doctype": "PV Formula", **{k: v for k, v in f.items() if k != "components"}})
			for index, weight in f["components"]:
				doc.append("components", {"price_index": index, "weight_pct": weight})
			doc.insert(ignore_permissions=True)
	for reason in LOST_REASONS:
		if not frappe.db.exists("Opportunity Lost Reason", reason):
			frappe.get_doc({"doctype": "Opportunity Lost Reason", "lost_reason": reason}).insert(ignore_permissions=True)


SETTINGS_DEFAULTS = {"default_pv_formula": "Straight Index - All Materials", "min_conversion_margin_pct": 15, "metal_rate_validity_days": 7, "duplicate_check": "Warn",
	"require_order_acknowledgement": 1, "send_follow_up_reminders": 1, "submission_due_days": 7, "design_task_due_days": 3,
	"purchase_variance_alert_pct": 3, "whatsapp_channel": "Click-to-chat Link", "default_country_code": "91",
	"pdf_link_validity_days": 30}


def seed_settings():
	"""Defaults of a single doctype are not written for fields added after its first save: fill the unset ones."""
	for field, value in SETTINGS_DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": "Entraco CRM Settings", "field": field}):
			frappe.db.set_single_value("Entraco CRM Settings", field, value)


# starting discount limits (SAL-08); Entraco sets its own in Entraco CRM Settings
DISCOUNT_LIMITS = [("Sales User", 5, "Sales executive"), ("Sales Manager", 10, "Sales head"),
	("System Manager", 100, "Director / management")]

SIGN = "\n\nRegards,\n{{ frappe.db.get_value('User', frappe.session.user, 'full_name') }}\nEntraco BKS Busduct Pvt. Ltd."
MESSAGE_TEMPLATES = [
	{"template_name": "Enquiry Acknowledgement", "reference_doctype": "Busduct Enquiry", "attach_print": 0,
		"subject": "Your enquiry {{ doc.name }}: {{ doc.project_name or '' }}",
		"message": "Dear {{ contact_name }},\n\nThank you for your enquiry for {{ doc.project_name or 'your project' }}"
			"{% if doc.busduct_types %} ({{ doc.busduct_types }}){% endif %}. Our reference is {{ doc.name }}."
			"{% if doc.submission_due_date %} We will send our offer by {{ frappe.format(doc.submission_due_date, 'Date') }}.{% endif %}" + SIGN},
	{"template_name": "Quotation to Customer", "reference_doctype": "Quotation", "print_format": "Busduct Quotation",
		"subject": "Quotation {{ doc.name }}{% if doc.quotation_revision %} Rev. {{ doc.quotation_revision }}{% endif %}: {{ doc.entraco_subject or '' }}",
		"message": "Dear {{ contact_name }},\n\nPlease find our quotation {{ doc.name }}"
			"{% if doc.quotation_revision %} (Rev. {{ doc.quotation_revision }}){% endif %} for {{ doc.entraco_subject or 'busduct' }}, "
			"value {{ frappe.format(doc.grand_total, {'fieldtype': 'Currency', 'options': doc.currency}) }}"
			"{% if doc.valid_till %}, valid till {{ frappe.format(doc.valid_till, 'Date') }}{% endif %}."
			"{% if pdf_link %}\n\nPDF: {{ pdf_link }}{% endif %}" + SIGN},
	{"template_name": "Order Acknowledgement to Customer", "reference_doctype": "Order Acknowledgement",
		"print_format": "Order Acknowledgement",
		"subject": "Order acknowledgement {{ doc.name }} for your PO {{ doc.po_no }}",
		"message": "Dear {{ contact_name }},\n\nWe acknowledge your purchase order {{ doc.po_no }}"
			"{% if doc.po_date %} dated {{ frappe.format(doc.po_date, 'Date') }}{% endif %}. Our job no. is {{ doc.job_no }}."
			"{% if pdf_link %}\n\nOrder acknowledgement: {{ pdf_link }}{% endif %}" + SIGN},
	{"template_name": "Sales Order Confirmation", "reference_doctype": "Sales Order",
		"subject": "Order confirmation {{ doc.name }} (your PO {{ doc.po_no or '' }})",
		"message": "Dear {{ contact_name }},\n\nYour order {{ doc.po_no or doc.name }} is booked as {{ doc.name }}"
			"{% if doc.job_no %}, job no. {{ doc.job_no }}{% endif %}, delivery by {{ frappe.format(doc.delivery_date, 'Date') }}."
			"{% if pdf_link %}\n\nOrder: {{ pdf_link }}{% endif %}" + SIGN},
	{"template_name": "Design Input Request", "reference_doctype": "Design Input Task", "send_to": "Assigned Design Engineer",
		"attach_print": 0, "subject": "Design input {{ doc.name }}: {{ doc.task_type }} for {{ doc.project_name or doc.busduct_enquiry }}",
		"message": "Dear {{ contact_name }},\n\nPlease take up {{ doc.task_type }} for enquiry {{ doc.busduct_enquiry }} "
			"({{ doc.customer_name or '' }}, {{ doc.project_name or '' }}) by {{ frappe.format(doc.required_by, 'Date') }}."
			"{% if doc.scope_summary %}\nScope: {{ doc.scope_summary }}{% endif %}"
			"\n\n{{ frappe.utils.get_url_to_form(doc.doctype, doc.name) }}" + SIGN},
]


def seed_once():
	"""Starting discount limits and message templates. Run once (install and patch), so Entraco's own changes stay."""
	s = frappe.get_single("Entraco CRM Settings")
	if not s.get("discount_limits"):
		for role, pct, remarks in DISCOUNT_LIMITS:
			if frappe.db.exists("Role", role):
				s.append("discount_limits", {"role": role, "max_discount_pct": pct, "remarks": remarks})
		s.flags.ignore_mandatory = True
		s.save(ignore_permissions=True)
	for t in MESSAGE_TEMPLATES:
		if not frappe.db.exists("CRM Message Template", t["template_name"]):
			doc = frappe.get_doc({"doctype": "CRM Message Template", "channel": "Email and WhatsApp", "enabled": 1,
				"attach_print": 1, "send_to": "Customer Contact", **t})
			if doc.print_format and not frappe.db.exists("Print Format", doc.print_format):
				doc.print_format = None
			doc.insert(ignore_permissions=True)
	frappe.db.commit()
