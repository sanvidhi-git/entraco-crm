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

## Metal-linked pricing

Busduct prices move with copper and aluminium. The app prices a busduct line from its metal content
(BRD chapter 5):

* **Metal Rate**: dated rate per kg of copper, aluminium (and tin, silver, nickel, steel), with source (MCX, LME,
  supplier quote, internal) and reference. Quotations use the latest rate on or before their metal-rate date.
* **Metal kg per unit** sits on the Item (copper / aluminium kg per stock unit) and can be given per enquiry line.
  An enquiry line with a conductor and metal kg becomes a **metal-linked quotation line**:
  `rate = metal kg / unit x metal rate + conversion value / unit`, less any discount. The quotation shows total
  copper and aluminium kg, metal value and conversion value.
* **Floor price**: metal cost x (1 + minimum conversion margin %, default 15). A line below the floor cannot be
  submitted until a Sales Manager uses *Metal Pricing > Approve Below Floor*; a further price cut drops that approval.
* **Stale rate**: a quotation whose metal-rate date is older than the validity (default 7 days) cannot be
  submitted; *Metal Pricing > Refresh Metal Rates* re-prices the draft at today's rate.
* **Price basis**: Firm or Price Variation (metal) Clause. The quotation's rate date and copper / aluminium rates
  go to the order acknowledgement as the **basis rates** (editable in the order review) and are locked on the
  sales order with each line's metal content.
* **Reports**: *Price Variation Statement* (each dispatch on a PV-clause order: metal kg x (rate on dispatch date
  - basis rate), positive to invoice, negative to credit) and *Open Order Metal Exposure* (undelivered metal on
  open orders at today's rate: margin impact on firm orders, recoverable PV on PV orders). Copper and aluminium
  rate-trend charts sit on the home workspace.

## The flow

```
Busduct Project (client project)
   └─ Busduct Enquiry  ── one per contractor / OEM / client                  status
        │  Forward for Technical Clearance  → design engineer gets a to-do   Under Technical Clearance
        │  Mark Technically Cleared                                          Technically Cleared
        │  Create > Data Sheet (F-Sales-03)
        │  Create > Customer   (new enquirer → Customer + Contact + Address)
        │  Create > Quotation  → metal-linked lines priced, floor / stale checks
        │                        → submit (cancel + amend = Rev. 1, 2 …)      Quoted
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
| Entraco CRM | Busduct Project, Consultant, Market Sector, Sales Office, Metal Rate, Entraco CRM Settings; metal pricing logic; home workspace, dock |
| Enquiry Management | Busduct Enquiry (+ items, follow-ups), Busduct Data Sheet; 5 registers; quotation and data-sheet prints |
| Order Booking | Order Acknowledgement (+ items); PO Register, Client List, Price Variation Statement, Open Order Metal Exposure; acknowledgement print |

Standard ERPNext doctypes used: Customer, Contact, Address, Quotation, Sales Order, Item, Competitor,
Opportunity Lost Reason. Custom fields (created on migrate): Item (copper / aluminium kg per unit); Quotation (enquiry, project,
subject, Rev., price basis, metal-rate date and rates, metal totals, floor approval); Quotation Item and Sales
Order Item (type / rating, dimensions, metal-linked, metal, kg / unit, conversion value, metal rate, floor rate,
metal value); Sales Order (enquiry, project, order acknowledgement, job no., locked metal basis); Customer
(busduct party type).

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
clearance requests, duplicate check mode, minimum conversion margin and metal-rate validity. Enter today's
copper and aluminium rates in **Metal Rate** and the metal kg per unit on busduct items. Starting masters (14 market sectors, sales offices Ahmedabad /
Kolkata / Thane / Nashik HO, 8 lost-order reasons) are created on install and can be edited.

## Test

```bash
bench --site <test-site> execute entraco_crm.tests.scenario_enquiry_to_order.run
```

The scenario (32 checks) registers a client project, enquiries from a contractor and an OEM for it, the
duplicate check, clearance, data sheet, customer creation, metal rates, a metal-linked quotation (price, floor
block and approval, stale-rate block and refresh), revision, follow-up reminder, a lost order, order
acknowledgement with contract review and copper basis, the sales-order block, the sales order with the basis
locked, a dispatch with its price variation and open-order exposure, all nine registers, the three print
formats, and the reversal on cancelling the dispatch and order. It creates users and
transactions: run it on a test site only.

See [DESIGN.md](DESIGN.md) for the design choices and what is left for the next phase.
