import frappe

APP_ROLES = {"Sales User", "Sales Manager", "CRM Design Engineer", "System Manager"}


def has_app_permission():
	"""Who sees the Entraco CRM tile on the /apps screen and the desk."""
	if frappe.session.user == "Administrator":
		return True
	return bool(APP_ROLES & set(frappe.get_roles()))
