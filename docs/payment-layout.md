# Compact payment screen and button shortcuts

The main checkout separates amount entry from payment review and keeps **Complete Sale** in a fixed footer. Tall phones stack the sections; narrow, short displays use two compact columns. The amount, tender entry, methods and completion remain visible in the tested 1440×900, 1024×600, 800×480, 640×480, 390×844, 360×640, 320×568, 320×480 and 667×375 CSS-pixel viewports, including cash counting and required card references. Browser zoom changes the available CSS-pixel viewport.

**Count cash** replaces quick amounts with denomination buttons. On short phones this temporarily replaces the method review area; return with **F6**, or add the default tender with **F4**. On compact screens, an existing split uses a method selector instead of a tall list of method buttons. Required references stay in the payment review, and **F9** selects the page and field that needs attention. The main footer stays available while reviewing method or split pages.

**Options** opens a separate dialog for currency choices, credit, loyalty, cashback, gift cards and saving change as points. Extended optional forms can scroll inside that dialog. **Back to payment / Escape** returns to the main screen. Customer-display actions also sit behind one Display button. No payment totals, cash/card over-tender rules, reference requirements or approval rules change.

## Keys while payment is open

| Key | Button/action |
| --- | --- |
| Escape | Back to sale; from Options, back to payment |
| F2 | Focus/select amount |
| F3 | Choose customer |
| F4 / Enter in amount | Add the default/selected payment method |
| F5 | Focus Next payment method when a compact split is shown |
| F6 | Toggle cash counter/quick amounts |
| F7 | Open customer-display switches, when enabled |
| F8 | Payment Options |
| F9 | Focus the first missing required reference |
| F10 | Complete only a valid payment |
| Alt+1–4 | Add one of the current method-page tenders |
| Alt+Q/W/E/R | Choose a quick amount |
| Alt+A/S/D/F/G/H/J/K/L/Z/X/C | Count LKR 5000/2000/1000/500/200/100/50/20/10/5/2/1 while the counter is open |
| Alt+Backspace | Clear cash count |
| Alt+Delete | Remove selected customer |
| Alt+Left/Right | Change method page |
| Alt+Up/Down | Change added-payment page |
| Alt+Shift+1/2 | Remove the corresponding visible split payment |

In Options, the buttons show **Alt+L** use points, **Alt+S** store credit, **Alt+B** cashback, **Alt+O** on account, **Alt+R** retry credit quote, **Alt+G** gift card, **Alt+K** check gift card and **Alt+A** apply it. These work only when the corresponding enabled action is available. Currency selectors, checkboxes and remaining controls use standard Tab, arrows, Space and Enter.

Keys do not bypass blocked tender methods, required references, locked tills, lost selling permissions, shift ownership or open customer/approval/display dialogs. Payment Options cannot confirm the sale behind it. Ordinary typing, input composition and held-key repeats remain unaffected.

The Sell screen also shows badges beside search (**F2**), customer (**F3**), Pay (**F4**), park (**F6**), retrieve (**F7**), price check (**F8**), shortcut help (**F9**) and receipt/thank-you completion (**F10**). Function keys are contextual: for example, F8 means Price check in Sell and Options inside payment.

Screenshots: [800×480 checkout](screenshots/payment-fit/payment-800x480.png), [320×480 checkout](screenshots/payment-fit/payment-320x480.png), [phone checkout](screenshots/payment-fit/payment-390x844.png), [split-reference review](screenshots/payment-fit/split-reference.png).
