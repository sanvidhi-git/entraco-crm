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

def _metal_header(after, locked):
	basis = " (basis)" if locked else ""
	return [
		{"fieldname": "metal_pricing_section", "fieldtype": "Section Break", "label": "Metal Pricing", "insert_after": after,
			"collapsible": 1, "collapsible_depends_on": "eval:doc.total_metal_value"},
		{"fieldname": "price_basis", "fieldtype": "Select", "label": "Price Basis", "insert_after": "metal_pricing_section",
			"options": "Firm\nPrice Variation (metal) Clause", "default": "Firm", "allow_on_submit": 0},
		{"fieldname": "metal_rate_date", "fieldtype": "Date", "label": "Metal Rate Date" + basis, "insert_after": "price_basis",
			"read_only": 1, "no_copy": 0},
		{"fieldname": "copper_rate", "fieldtype": "Currency", "label": "Copper Rate / kg" + basis, "options": "Company:company:default_currency",
			"insert_after": "metal_rate_date", "read_only": 1},
		{"fieldname": "aluminium_rate", "fieldtype": "Currency", "label": "Aluminium Rate / kg" + basis,
			"options": "Company:company:default_currency", "insert_after": "copper_rate", "read_only": 1},
		{"fieldname": "metal_pricing_column", "fieldtype": "Column Break", "insert_after": "aluminium_rate"},
		{"fieldname": "total_copper_kg", "fieldtype": "Float", "label": "Total Copper (kg)", "insert_after": "metal_pricing_column",
			"read_only": 1, "precision": "2"},
		{"fieldname": "total_aluminium_kg", "fieldtype": "Float", "label": "Total Aluminium (kg)", "insert_after": "total_copper_kg",
			"read_only": 1, "precision": "2"},
		{"fieldname": "total_metal_value", "fieldtype": "Currency", "label": "Metal Value", "options": "currency",
			"insert_after": "total_aluminium_kg", "read_only": 1},
		{"fieldname": "total_conversion_value", "fieldtype": "Currency", "label": "Conversion Value", "options": "currency",
			"insert_after": "total_metal_value", "read_only": 1},
	]


def _metal_item(after, locked):
	return [
		{"fieldname": "metal_linked", "fieldtype": "Check", "label": "Metal-linked Price", "insert_after": after, "read_only": locked,
			"in_list_view": 0},
		{"fieldname": "metal", "fieldtype": "Select", "label": "Metal", "options": "\nCopper\nAluminium", "insert_after": "metal_linked",
			"depends_on": "metal_linked", "read_only": locked},
		{"fieldname": "metal_kg_per_unit", "fieldtype": "Float", "label": "Metal kg / Unit", "insert_after": "metal",
			"depends_on": "metal_linked", "precision": "3", "read_only": locked},
		{"fieldname": "conversion_value_per_unit", "fieldtype": "Currency", "label": "Conversion Value / Unit", "options": "currency",
			"insert_after": "metal_kg_per_unit", "depends_on": "metal_linked", "read_only": locked},
		{"fieldname": "metal_rate", "fieldtype": "Currency", "label": "Metal Rate / kg", "options": "currency",
			"insert_after": "conversion_value_per_unit", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "metal_cost_per_unit", "fieldtype": "Currency", "label": "Metal Cost / Unit", "options": "currency",
			"insert_after": "metal_rate", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "floor_rate", "fieldtype": "Currency", "label": "Floor Rate", "options": "currency",
			"insert_after": "metal_cost_per_unit", "depends_on": "metal_linked", "read_only": 1},
		{"fieldname": "total_metal_kg", "fieldtype": "Float", "label": "Total Metal (kg)", "insert_after": "floor_rate",
			"depends_on": "metal_linked", "read_only": 1, "precision": "2"},
		{"fieldname": "metal_value", "fieldtype": "Currency", "label": "Metal Value", "options": "currency",
			"insert_after": "total_metal_kg", "depends_on": "metal_linked", "read_only": 1},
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
		*_metal_header("quotation_revision", locked=False),
		{"fieldname": "below_floor", "fieldtype": "Check", "label": "Below Floor Price", "insert_after": "total_conversion_value",
			"read_only": 1, "no_copy": 1},
		{"fieldname": "below_floor_rows", "fieldtype": "Data", "label": "Rows Below Floor", "insert_after": "below_floor",
			"read_only": 1, "no_copy": 1, "depends_on": "below_floor"},
		{"fieldname": "floor_approved_by", "fieldtype": "Link", "label": "Below-floor Approved By", "options": "User",
			"insert_after": "below_floor_rows", "read_only": 1, "no_copy": 1, "depends_on": "below_floor"},
		{"fieldname": "floor_approved_value", "fieldtype": "Currency", "label": "Approved at Net Total", "options": "currency",
			"insert_after": "floor_approved_by", "read_only": 1, "no_copy": 1, "hidden": 1},
	],
	"Quotation Item": [
		{"fieldname": "busduct_rating", "fieldtype": "Data", "label": "Type / Rating", "insert_after": "item_name"},
		{"fieldname": "dimensions", "fieldtype": "Data", "label": "Dimensions", "insert_after": "busduct_rating"},
		*_metal_item("dimensions", locked=0),
	],
	"Sales Order": [
		{"fieldname": "busduct_section", "fieldtype": "Section Break", "label": "Busduct Enquiry", "insert_after": "po_date",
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
		{"fieldname": "busduct_rating", "fieldtype": "Data", "label": "Type / Rating", "insert_after": "item_name", "read_only": 1},
		*_metal_item("busduct_rating", locked=1),
	],
	"Item": [
		{"fieldname": "metal_section", "fieldtype": "Section Break", "label": "Metal Content (per stock unit)",
			"insert_after": "description", "collapsible": 1},
		{"fieldname": "copper_kg_per_unit", "fieldtype": "Float", "label": "Copper (kg per unit)", "insert_after": "metal_section",
			"precision": "3"},
		{"fieldname": "metal_column", "fieldtype": "Column Break", "insert_after": "copper_kg_per_unit"},
		{"fieldname": "aluminium_kg_per_unit", "fieldtype": "Float", "label": "Aluminium (kg per unit)", "insert_after": "metal_column",
			"precision": "3"},
	],
	"Customer": [
		{"fieldname": "busduct_party_type", "fieldtype": "Select", "label": "Busduct Party Type",
			"options": "\nEPC / MEP Contractor\nElectrical Contractor\nOEM / Panel Builder\nEnd Client\nConsultant\nTrader / Dealer\nOther",
			"insert_after": "customer_type"},
	],
}

# read access on standard doctypes the design engineer looks at
STANDARD_PERMISSIONS = {
	"Customer": {"CRM Design Engineer": ("read",)},
	"Quotation": {"CRM Design Engineer": ("read",)},
	"Item": {"CRM Design Engineer": ("read",)},
}


def after_install():
	setup()


def after_migrate():
	setup()


def setup():
	create_roles()
	create_custom_fields(CUSTOM_FIELDS, ignore_validate=True, update=True)
	grant_standard_permissions()
	seed_masters()
	seed_settings()
	frappe.db.commit()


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
	for sector in SECTORS:
		if not frappe.db.exists("Market Sector", sector):
			frappe.get_doc({"doctype": "Market Sector", "sector_name": sector}).insert(ignore_permissions=True)
	for office, state in SALES_OFFICES:
		if not frappe.db.exists("Sales Office", office):
			frappe.get_doc({"doctype": "Sales Office", "office_name": office, "state": state,
				"city": office.replace(" HO", "")}).insert(ignore_permissions=True)
	for reason in LOST_REASONS:
		if not frappe.db.exists("Opportunity Lost Reason", reason):
			frappe.get_doc({"doctype": "Opportunity Lost Reason", "lost_reason": reason}).insert(ignore_permissions=True)


SETTINGS_DEFAULTS = {"min_conversion_margin_pct": 15, "metal_rate_validity_days": 7, "duplicate_check": "Warn",
	"require_order_acknowledgement": 1, "send_follow_up_reminders": 1, "submission_due_days": 7}


def seed_settings():
	"""Defaults of a single doctype are not written for fields added after its first save: fill the unset ones."""
	for field, value in SETTINGS_DEFAULTS.items():
		if not frappe.db.exists("Singles", {"doctype": "Entraco CRM Settings", "field": field}):
			frappe.db.set_single_value("Entraco CRM Settings", field, value)
