"""Email and WhatsApp from the CRM record (BRD CRM-10 and the alerts in chapter 16.3).

A CRM Message Template gives the text for a document type (enquiry acknowledgement, quotation, order acknowledgement,
sales order confirmation, design input request). Send by Email / WhatsApp on the form renders it for the record and:

* email: goes out through the site's email account as a Communication on the record, with the PDF attached;
* WhatsApp: with the Frappe WhatsApp app installed on site (Settings > WhatsApp Sending = Frappe WhatsApp App) a
  WhatsApp Message is created and sent through the WhatsApp Business API; until then a click-to-chat link
  (wa.me) opens WhatsApp with the message and a shareable PDF link filled in, and the send is logged on the record.
"""

import re
from urllib.parse import quote, urlencode

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_url, nowdate

from entraco_crm.utils.settings import crm_settings

DEFAULT_PRINT = {"Quotation": "Busduct Quotation", "Order Acknowledgement": "Order Acknowledgement",
	"Busduct Data Sheet": "Busduct Data Sheet"}


# ------------------------------------------------------------------ recipients
def recipients(doc, send_to="Customer Contact"):
	"""(email, mobile, name) of who the message goes to."""
	if send_to == "Assigned Design Engineer" or doc.doctype == "Design Input Task":
		return user_contact(doc.get("assigned_to"))
	enquiry = enquiry_of(doc)
	if send_to == "Enquiry Owner":
		return user_contact(enquiry.enquiry_owner if enquiry else doc.owner)
	email = doc.get("contact_email") or doc.get("email_id")
	mobile = doc.get("contact_mobile") or doc.get("mobile_no")
	name = doc.get("contact_display") or doc.get("contact_person")
	if enquiry and (not email or not mobile):
		email = email or enquiry.email_id
		mobile = mobile or enquiry.mobile_no
		name = name or enquiry.contact_person
	return email, mobile, name


def user_contact(user):
	if not user:
		return None, None, None
	u = frappe.db.get_value("User", user, ["email", "mobile_no", "full_name"], as_dict=True) or {}
	return u.get("email"), u.get("mobile_no"), u.get("full_name")


def enquiry_of(doc):
	if doc.doctype == "Busduct Enquiry":
		return doc
	name = doc.get("busduct_enquiry")
	return frappe.get_doc("Busduct Enquiry", name) if name and frappe.db.exists("Busduct Enquiry", name) else None


def normalise_mobile(mobile):
	digits = re.sub(r"\D", "", mobile or "")
	if not digits:
		return ""
	digits = digits.lstrip("0") if len(digits) == 11 and digits.startswith("0") else digits
	code = re.sub(r"\D", "", crm_settings().default_country_code or "91")
	return code + digits if len(digits) == 10 else digits


# ------------------------------------------------------------------ rendering
def pdf_link(doc, print_format=None):
	"""A link anyone with it can open for the settings' validity, without a login (Document Share Key)."""
	days = cint(crm_settings().pdf_link_validity_days) or 30
	key = doc.get_document_share_key(expires_on=add_days(nowdate(), days))
	args = {"doctype": doc.doctype, "name": doc.name, "key": key}
	if print_format:
		args["format"] = print_format
	return get_url("/api/method/frappe.utils.print_format.download_pdf?" + urlencode(args))


def templates_for(doctype):
	return frappe.get_all("CRM Message Template", filters={"reference_doctype": doctype, "enabled": 1},
		fields=["name", "channel", "send_to", "attach_print", "print_format"], order_by="name asc")


@frappe.whitelist()
def get_message(doctype, name, template=None):
	"""Rendered subject and message, recipients and channels for the Send dialog."""
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	options = templates_for(doctype)
	t = frappe.get_doc("CRM Message Template", template) if template else (
		frappe.get_doc("CRM Message Template", options[0].name) if options else None)
	print_format = (t.print_format if t and t.attach_print else None) or DEFAULT_PRINT.get(doctype)
	send_to = t.send_to if t else "Customer Contact"
	email, mobile, contact = recipients(doc, send_to)
	context = {"doc": doc, "contact_name": contact or _("Sir / Madam"), "pdf_link": "", "company": doc.get("company")}
	attach = bool(t.attach_print) if t else True
	if attach:
		context["pdf_link"] = pdf_link(doc, print_format)
	subject = frappe.render_template(t.subject, context) if t and t.subject else f"{_(doctype)} {doc.name}"
	message = frappe.render_template(t.message, context) if t else ""
	return {
		"templates": [o.name for o in options],
		"template": t.name if t else None,
		"channel": t.channel if t else "Email and WhatsApp",
		"email": email, "mobile": mobile, "subject": subject, "message": message,
		"attach_print": attach, "print_format": print_format,
		"whatsapp_channel": crm_settings().whatsapp_channel or "Click-to-chat Link",
	}


# ------------------------------------------------------------------ sending
@frappe.whitelist()
def send(doctype, name, email=0, whatsapp=0, recipients_email=None, mobile=None, subject=None, message=None, attach_print=1,
		print_format=None, template=None):
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if not frappe.has_permission(doctype, "email", doc) and not frappe.has_permission(doctype, "write", doc):
		frappe.throw(_("Not permitted to send this document"), frappe.PermissionError)
	out = {}
	if cint(email):
		if not recipients_email:
			frappe.throw(_("Give the email address"))
		out["email"] = send_email(doc, recipients_email, subject, message, cint(attach_print), print_format)
	if cint(whatsapp):
		number = normalise_mobile(mobile)
		if not number:
			frappe.throw(_("Give the mobile number for WhatsApp"))
		out.update(send_whatsapp(doc, number, message, template))
	return out


def send_email(doc, to, subject, message, attach_print, print_format):
	from frappe.core.doctype.communication.email import make

	if not frappe.db.exists("Email Account", {"enable_outgoing": 1}):
		frappe.throw(_("No outgoing email account is set up on this site (Email Account with Enable Outgoing). "
			"WhatsApp can still be sent."), title=_("Email Not Set Up"))
	result = make(doctype=doc.doctype, name=doc.name, content=(message or "").replace("\n", "<br>"), subject=subject,
		recipients=to, send_email=True, print_format=(print_format or DEFAULT_PRINT.get(doc.doctype) or "Standard") if attach_print else None,
		print_letterhead=True)
	return result.get("name") if isinstance(result, dict) else result


def whatsapp_app_installed():
	return bool(frappe.db.exists("DocType", "WhatsApp Message"))


def send_whatsapp(doc, number, message, template=None):
	mode = crm_settings().whatsapp_channel or "Click-to-chat Link"
	if mode == "Frappe WhatsApp App":
		if not whatsapp_app_installed():
			frappe.throw(_("The Frappe WhatsApp app is not installed on this site. Set WhatsApp Sending to Click-to-chat Link in Entraco CRM Settings."))
		wa_template = frappe.db.get_value("CRM Message Template", template, "whatsapp_template") if template else None
		msg = frappe.get_doc({
			"doctype": "WhatsApp Message", "type": "Outgoing", "to": number, "message": message, "content_type": "text",
			"reference_doctype": doc.doctype, "reference_name": doc.name,
			**({"use_template": 1, "template": wa_template} if wa_template else {}),
		})
		msg.insert(ignore_permissions=True)
		return {"whatsapp": "sent", "whatsapp_message": msg.name}
	log_whatsapp(doc, number, message)
	return {"whatsapp": "link", "whatsapp_url": f"https://wa.me/{number}?text={quote(message or '')}"}


def log_whatsapp(doc, number, message):
	frappe.get_doc({
		"doctype": "Communication", "communication_type": "Communication", "communication_medium": "Chat",
		"sent_or_received": "Sent", "subject": _("WhatsApp to +{0}").format(number), "content": (message or "").replace("\n", "<br>"),
		"phone_no": number, "reference_doctype": doc.doctype, "reference_name": doc.name, "status": "Linked",
		"sender": frappe.session.user,
	}).insert(ignore_permissions=True)
