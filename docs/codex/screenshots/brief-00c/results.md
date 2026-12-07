# Brief 00c sign-up evidence

Captured on 7 December 2026 in headless Chrome. The browser loaded public pages with non-read requests blocked. Zero sign-ups reached production. The screenshots are form crops at a 1280 px viewport, with email fields left empty for the captures.

| Surface | Desktop capture | Selected preferences | Submit HTTP status | Full-page success at 1280 and 375 px |
| --- | --- | --- | --- | --- |
| [Blog newsletter](https://asktherecruiter.com/blog/) | [Before submit](blog-before-submit-1280.png) | Blog only | Not observed | Not captured |
| [Talent Intelligence Tracker](https://asktherecruiter.com/blog/talent-intelligence-tracker/) | [Before submit](tit-before-submit-1280.png), [S1 as opened](tit-s1-form-1280.png) | United States and Hiring only | Not checked | Not captured |
| [AI Layoff Tracker](https://asktherecruiter.com/blog/ai-layoff-tracker/) | [Before submit](alt-before-submit-1280.png) | Layoffs only, weekly default | Not checked | Not captured |

The [blog article form](article-form-1280.png) is from the [resume match score article](https://asktherecruiter.com/blog/resume-match-score-job-description/). The live cookie banner overlaps the upper-right edge of the selected TIT form capture.

## Browser fixture result

The Blog fixture click left required location, industry, and role pickers empty. The form markup marks all three as required, which is consistent with browser validation preventing the request. The browser reported the following error after 25 seconds. The submission sequence stopped there with no retry. The TIT and ALT captures used only read-only interactions.

```text
cdp.CDPError: Timed out waiting for document.querySelector("#tit-signup-footer")?.innerText.includes("Check your inbox for a confirmation link if these subscriptions need confirmation.")
```

## Subscriber and email evidence

Subscriber status, actual list membership, subscription status, and confirmation email queue or delivery are **not checked for any of the three addresses**. The protected workflow and Listmonk were not accessed. The production-data and secrets restrictions prevented that portion of the brief.

The checked-in TIT fixture maps Blog to list 4 and Hiring to list 16, checks that the provider list is configured for double opt-in, and mocks the confirmation request. The AI Layoff Tracker uses its own WordPress confirmation flow and its Listmonk mirror maps Layoffs to list 9. That mirror creates contacts only after WordPress confirmation, when it marks them already confirmed in Listmonk. An unconfirmed Listmonk entry is therefore not the documented proof for the ALT digest form. [TIT fixture](../../../../tests/php/signup_form.php) · [ALT Listmonk mirror](https://github.com/dk-forge/ai-layoff-tracker/blob/e6c6aa979feabe07639b1f4bd9ddbb6e68023dd6/wordpress-plugin/ai-layoff-tracker/includes/listmonk-sync.php)

## Checks

- Relevant offline pytest suites passed with 49 passed and 0 failed.
- Plugin PHP syntax checks passed for all 48 files.
- The evidence is in the workspace as uncommitted changes for the workflow. No branch was pushed and no PR was opened. The requested PR title is `Brief 00c live sign-up proof` with `Refs dk-forge/todo`.
