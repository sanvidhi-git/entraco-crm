# Entraco CRM (`entraco_crm`)

Frappe / ERPNext v16 app for **Entraco BKS Busduct Pvt. Ltd.**, Nashik: the busduct sales process from the
first enquiry to the sales order. Built by Sanvidhi Tech Pvt. Ltd.; the code is owned by Entraco BKS.

Busduct is engineered to order for a client's project, and the same project is usually enquired by several
EPC / MEP contractors and OEMs (panel builders) — or by the client directly. Every enquiry is therefore
registered against one **Busduct Project** (the original client project) and names its own enquirer, so the
sales team sees in one place who asked, who was quoted at what value, and who placed the order.

The forms follow Entraco's ISO 9001 sales formats (master lists L-Sales-01 and L-MKT-02):

| Format | Name | In the app |
|--------|------|------------|
| F-SALES-01 | Enquiry Register | **Busduct Enquiry** (one record per enquiry) and report *Enquiry Register* in the same column layout |
| F-SALES-02 | Quotation (prices / summary) | standard **Quotation** made from the enquiry, revision number, print format *Busduct Quotation* |
| F-SALES-03 | Data Sheet | **Busduct Data Sheet** (sections 1–14 of the format), print format *Busduct Data Sheet* |
| F-SALES-04 | PO Register | report *PO Register* (from sales orders) |
| F-SALES-05 | Client List | report *Client List* (customer, project, what was supplied) |
| F-SALES-06 | Internal Order Acknowledgement | **Order Acknowledgement** (job no., PO, delivery, drawing / technical / site contacts, contract review), print format *Order Acknowledgement* |
| F-MKT-01 | Marketing Plan vs Achievement | report *Marketing Plan vs Achievement* (expected vs actual finalisation, with chart) |
| F-MKT-02 | Lost Order Register | *Mark Lost* on the enquiry (reason, competitor, competitor price) and report *Lost Order Register* |

## The flow

```
Busduct Project (client project)
   └─ Busduct Enquiry  ── one per contractor / OEM / client                  status
        │  Forward for Technical Clearance  → design engineer gets a to-do   Under Technical Clearance
        │  Mark Technically Cleared                                          Technically Cleared
        │  Create > Data Sheet (F-Sales-03)
        │  Create > Customer   (new enquirer → Customer + Contact + Address)
        │  Create > Quotation  → submit (cancel + amend = Rev. 1, 2 …)        Quoted
        │  Add Follow-up       → daily reminder to the owner
        │  Mark Lost           → reason, competitor, price                    Lost
        │  Create > Order Acknowledgement (PO received)
        │        review 4 points → Sales Manager approves (submit)           PO Received
        └─ Create > Sales Order (from the approved acknowledgement) → submit  Order Received
```

* **Duplicate check** — same project + same enquirer: warn, block or off (*Entraco CRM Settings*).
* **Other enquiries on this project** are listed on every enquiry and on the project.
* **Sales order control** — a sales order made from an enquiry's quotation cannot be submitted until its order
  acknowledgement is approved (setting, on by default).
* **Status** is derived from the documents that follow and is never typed: Open → Under Technical Clearance →
  Technically Cleared → Quoted → PO Received → Order Received, or Lost / On Hold / Regretted / Cancelled.
* **Reminders** — a daily job raises to-dos for follow-ups due and offers due within two days.

## Navigation

The app appears on the **Apps** screen with its own logo and opens on the *Entraco CRM* workspace. Its dock
(left rail) carries three modules, each with its own sidebar: **Entraco CRM** (home, masters, all registers),
**Enquiries** (Enquiry Management) and **Order Booking**. Sites still on the *Desktop Icons* grid get the same
three icons (`desktop_icon/`).

| Module | Owns |
|--------|------|
| Entraco CRM | Busduct Project, Consultant, Market Sector, Sales Office, Entraco CRM Settings; home workspace, dock |
| Enquiry Management | Busduct Enquiry (+ items, follow-ups), Busduct Data Sheet; 5 registers; quotation and data-sheet prints |
| Order Booking | Order Acknowledgement (+ items); PO Register, Client List; acknowledgement print |

Standard ERPNext doctypes used: Customer, Contact, Address, Quotation, Sales Order, Item, Competitor,
Opportunity Lost Reason. Custom fields (created on migrate): Quotation (enquiry, project, subject, Rev.),
Quotation Item (type / rating, dimensions), Sales Order (enquiry, project, order acknowledgement, job no.),
Customer (busduct party type).

Roles: ERPNext **Sales User** (registers and quotes), **Sales Manager** (approves order acknowledgements,
reopens enquiries, settings) and the new **CRM Design Engineer** (technical clearance and data sheets).
Office-wise visibility is set with standard User Permissions on *Sales Office*.

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/sanvidhi-git/entraco-crm
bench --site <site> install-app entraco_crm
bench --site <site> migrate
bench build --app entraco_crm
```

Then open **Entraco CRM Settings**: default company, default sales office, the design engineer who receives
clearance requests, duplicate check mode. Starting masters (14 market sectors, sales offices Ahmedabad /
Kolkata / Thane / Nashik HO, 8 lost-order reasons) are created on install and can be edited.

## Test

```bash
bench --site <test-site> execute entraco_crm.tests.scenario_enquiry_to_order.run
```

The scenario (24 checks) registers a client project, enquiries from a contractor and an OEM for it, the
duplicate check, clearance, data sheet, customer creation, quotation and revision, follow-up reminder, a lost
order, order acknowledgement with contract review and approval rights, the sales-order block, the sales order,
all seven registers, the three print formats, and the reversal on cancelling the order. It creates users and
transactions: run it on a test site only.

See [DESIGN.md](DESIGN.md) for the design choices and what is left for the next phase.
