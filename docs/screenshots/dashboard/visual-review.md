# Mobile dashboard visual and behavior review

Reviewed against the approved [Quick Check](design/quick-check-concept.png), [four section](design/four-sections-concept.png), and [expanded insight](design/expanded-insights-concept.png) concepts. Screenshots use synthetic local QA data, not a live company.

| Comparison | Render evidence and result |
| --- | --- |
| Navigation | Five named top switches and Home/Search/POS/More bottom bar are present on every overview. The active section uses the approved blue treatment. See `quick-mobile.jpg`, `buying-mobile.jpg`, `selling-mobile.jpg`, `stock-mobile.jpg`, `accounting-mobile.jpg`. |
| Shape and palette | White/light-gray surfaces, rounded cards, blue accents, teal net figures and orange return/stock alerts follow the approved visual system. |
| Typography and amounts | System UI font, clear section titles and compact labels. Currency is smaller beside overview amounts so real six-digit totals fit narrow cards; expanded amounts retain two decimal places. |
| Expanded records | Back, scope/date/party/source/status/search controls, totals, chart, complete paginated records and visible Help are implemented. Desktop uses tables; phones use labelled record cards. See `purchases-expanded-{mobile,desktop}.jpg`. |
| Stock and dates | Stock shows quantities with units and a separate out-of-stock list. Cheque records distinguish cheque/received/issued/deposit/clearance dates and missing values. See `stock-mobile.jpg`, `cheques-expanded-{mobile,desktop}.jpg`. |
| Responsive behavior | Checked 390×844, 320×740 and 1280×900; no horizontal page overflow at 320 pixels. Section navigation can scroll independently. Fixed navigation respects bottom safe areas. |
| Added requirements | Source controls, Expand buttons, current/posted explanations, cheque summaries and visible guides intentionally add height compared with the initial overview concepts. Full pages scroll instead of squeezing text or hiding data. |
| Icons and charts | Reused the repository's consistent SVG line icon family; chart points, signed values and accessible figures are code-native. The approved UI mockups are documentation only and are not shipped as raster interfaces. |

Full-page captures place the fixed bottom bar at the captured viewport boundary; content below it is reached by normal scrolling. `quick-preview-mobile.jpg` shows the first viewport without this full-page capture artifact.

Browser checks covered all five section switches, expanded purchases, 20→27 record pagination, supplier/source/custom-date controls, Back, cheque date basis and state expansion, guides/tour, restricted and expired sessions, empty data, and console errors. No browser console errors were observed. The production build and 133 focused/regression backend tests passed; Python 3.7 parsing and whitespace checks passed. Native ERPNext integration, final company reconciliation and physical-device installation remain target-site checks.
