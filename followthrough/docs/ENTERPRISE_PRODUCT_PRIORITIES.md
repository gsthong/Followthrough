# Enterprise product direction — current scope and public evidence

User requests broader Slack/Discord and enterprise conversation-to-work automation, with focused PRs and tested private pushes. Priority0 is fixing reported navigation/onboarding bug before adding connectors.

## Public evidence checked, not invented survey
- Microsoft Work Trend Index infinite-workday page: https://www.microsoft.com/en-us/worklab/work-trend-index/breaking-down-infinite-workday fetchedHTTP200 but tool returned no usable articletext. Do not quote numeric claims as independently verified in this pass.
- Official Slack Events/Socket APIs already referenced in projectdocs; official Telegram BotAPI checked. These show integrationconstraints/capabilities, not enterpriseuserresearchorprevention/savingsmetrics.
- Asana Anatomy of Work page https://asana.com/resources/anatomy-of-work fetchedHTTP200 title'AnatomyofWork2023—RiseoftheConnectedEnterprise',butarticlebodynotextracted; no numericclaimsverified.
- AttemptedAtlassian state-of-teams2024 blogURLreturned404; notusedasevidence.
- OfficialDiscord Gateway documentation https://docs.discord.com/developers/events/gateway#privileged-intents fetchedHTTP200; permissions/privilegedmessagecontentmustbecheckedbeforelivebotcapture. API docsarecapabilityevidence,notuserresearch.
- Further independent research required before quantitativeproductclaims. No userinterview/survey was conducted by this project.

## Working product hypotheses (not measured research)
1.Tasks lost in meetings/chat need clear acceptance,owner,due andsource.
2.Requirement/deadlinecorrections mustmodify samecommitment,not duplicate.
3.Newstaff need projectcontext/decisions/historywithoutreadingallchannels.
4.Managers need explicitpending/blocked/overdue and reviewownership,not opaqueAIconfidence.
5.Largegroupmessages cause ownerambiguity: verifiedexternalIDs,aliasesandexplicitreviewmustremain.
6.Cross-toolupdates need actualfeedback/remoteconflictreconciliationandpause,not hiddenbackgroundwrites.
7.Meetingnotesmustseparateconfirmeddecisions/tasksfromproposalsandunknowns.
8.Connectoronboardingmustworksinsideapp, notrequireknowinghiddenStartsessionbutton.

## Delivery priorities
P0 hotfix: unauthenticatednavcurrentlychangesURLbutShellrendersWelcomeeverywhere. Actualpublictestconfirmed Startdemo201thenroute/tasksworks; fixmenu-start/routeintent,errorretry,session-firstfetch,tests+PR+deploy.
P1 next boundedPR: officialDiscordbottransport/sharedcanonicalbridge, no self-bot/privilegedintentassumption; no liveclaimswithouttoken/install.
P1 productworkflow: meetingminutes/export/contextualcorrectionacceptancealreadyimplemented; enterpriseassignment/reviewerpoliciesrequireexplicitworkspaceauth,nopublicdemoescalation.
P2 externaldestinations: maintainTrellocode/ICS/Markdown; Jira/Notion/etc requireeachauthorizedadapterandactualtestbeforeclaiming'allplatforms'.

No promise of universal private-inbox access or all integrationscompleted. No unsolicitedbulknotifications/reminderstoemployeeswithoutopt-in. No codeunrelatedtoP0buguntilhotfixverified.
