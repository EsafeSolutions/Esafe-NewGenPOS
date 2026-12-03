# Tasks and reminders

Open **Tasks** in POS navigation. **Add task** creates a server-saved task for the
current outlet, with a title, notes, due date, reminder time, priority and status.
Use **Open task** to edit or reopen work; use **Complete** to finish it. Filters
separate active, due/overdue, automatic and completed/cancelled work.

## Customers and employees

Search for a customer and select it to associate the task with that customer.
This is an internal follow-up record: it does not send a message or give the
customer access to the POS.

Search for an active employee in the outlet's company and select them to assign
the work. Employee selection requires native Employee read permission. An
employee with a linked, enabled User who can access the outlet sees the task in
their POS. Without a linked login, the task is still assigned to the employee,
but its creator/manager must track progress. No HRMS installation or roles are
added automatically; employee assignment needs an installed Employee DocType.

Creators and outlet managers can edit and reassign tasks. Assigned users can
update progress to Open, In progress, Completed or Cancelled. Other employees
cannot read the task. Outlet/company restrictions apply to managers too. Native
DocType APIs have no additional grants: the POS API enforces task access and
checks concurrent edits. Selecting a customer/employee respects native read
permissions; assignment never grants access to their underlying documents.

## Automatic reminders

When B2B is enabled, reminders derive from permitted source documents within
seven days of their due date, including overdue documents:

- Received cheques: deposit reminder one day before the cheque date at 09:00.
- Deposited cheques: bank clearance follow-up on the same schedule.
- Bounced or returned cheques: customer follow-up on the same schedule.
- Submitted, unpaid, non-return B2B invoices for the current outlet: collection
  reminder on the due date at 09:00.

Cheque reminders require cheque tracking and customer-payment access. Invoice
reminders require native invoice read access. Customer permissions are checked.
Cleared/cancelled cheques and paid/cancelled invoices disappear on refresh.
Use **Review in B2B** to review and act on the source document. Dismissing an
alarm does not clear a cheque, pay an invoice or complete a task.

## Alarms and limits

Times use the site's configured timezone, displayed on the Tasks screen.
Visual reminders are enabled across POS screens. Optional **Alarm sound** and
**Browser notifications** are preferences for this browser; notification access
is requested only when the user enables it. Browser policies may block sound or
notifications; visual alerts remain available. Notifications contain no customer
or employee details.

Alerts are checked every 15 seconds while POS is visible, online and unlocked.
Server data refreshes every five minutes, or immediately through **Refresh**.
Dismiss acknowledges the current reminder for this open session; **Snooze 15
min** schedules another local alert. Changed reminder times/cheque statuses can
alert again. A reload starts a new alert session. Preferences and snoozes do not
change the source records and are not cross-device acknowledgements.

POS must remain open for alarms. There is no closed-browser push, email, SMS or
scheduled server alarm in this module. Hidden tabs pause checks until visible;
offline and locked sessions pause alerts. Offline edits are disabled; cached
rows are labelled potentially stale. Switching outlet/user clears prior task
data, alarms and open editors. API failures clear cached task data; Retry reloads
it. At most 500 active tasks, 100 recently closed tasks and 500 automatic rows
are returned, with a visible truncation notice. Closed history cannot crowd out
active work. Automatic reminders are live views rather than persisted
assignable tasks; create a manual task when delegating a follow-up to an employee.

## Deployment and verification

Deploy source and regenerated `esafepos/public/pos/` assets together, then run
normal site migration to install **EsafePOS Task**. The table stores outlet,
customer, employee, linked assigned user, due/reminder times, priority, status,
notes and Frappe owner/audit metadata. No accounting documents are changed by
creating or completing tasks.

- `cd frontend` then `npm run build` verifies and generates the client.
- `cd frontend` then `node tasks-browser-check.mjs` exercises the real Vue
  components with simulated API responses, and writes desktop/mobile screenshots
  under `docs/screenshots/tasks/`.
- `python -m unittest esafepos.api.test_tasks` checks access boundaries,
  assignment, stale edits, dates and automatic-source filters without a bench.

Live migration, employee permissions, multi-user delivery and real cheque/invoice
status transitions require verification on a test Frappe site before production.

Local verification on 2026-12-03: production build and browser checks passed;
desktop/mobile screenshots were visually reviewed. The Python unit suite was
not executed because this workstation has no usable Python/Frappe runtime.
