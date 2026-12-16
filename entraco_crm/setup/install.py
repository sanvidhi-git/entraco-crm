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
	],
	"Quotation Item": [
		{"fieldname": "busduct_rating", "fieldtype": "Data", "label": "Type / Rating", "insert_after": "item_name"},
		{"fieldname": "dimensions", "fieldtype": "Data", "label": "Dimensions", "insert_after": "busduct_rating"},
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
