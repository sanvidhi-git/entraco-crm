import frappe


def crm_settings():
	"""Entraco CRM Settings, cached for the request."""
	if not getattr(frappe.local, "entraco_crm_settings", None):
		frappe.local.entraco_crm_settings = frappe.get_cached_doc("Entraco CRM Settings")
	return frappe.local.entraco_crm_settings
