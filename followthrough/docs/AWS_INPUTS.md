# AWS VPS deployment — exact owner inputs and safe handoff

No AWS instance access supplied yet; no remote changes or deployment claimed.

## Please provide (no private secrets in chat)
1. Instance public IP or hostname, AWS region (for network/DNS context), OS/version if known.
2. SSH username (ubuntu/ec2-user/etc), SSH port if not22.
3. Authentication: existing SSH agent identity or absolute PATH of private key already saved on this machine with0600 permissions. Never paste private key contents/password/APIsecret into chat. If remote access handled by another teammate, provide authorized connection command without secretvalues.
4. Explicit permission to deploy FOLLOWTHROUGH to this exact instance and restart only its app services; confirm whether existing websites/containers/databases must stay untouched. No permission to wipe disks, reset repositories, deletevolumes or changeunrelatedservices is assumed.
5. Domain/subdomain to use and who controls DNS. Point A/AAAA records to instance; confirm whether ports80/443 canbeopened in AWSsecuritygroup/hostfirewall. SSHaccessremainsrestricted.
6. Persistent disk path/capacity and backup expectations. PostgreSQLvolume and uploads/modelcache must surviveapprestart. TinyASRcache~149MiB plusCPU/RAMbudget; currentmeasuredASR~408MiBpeak/request,application/Postgresneedsadditionalheadroom.
7. Model plan: currentLLMendpointlocalhost20128 is on developer machine, **not available from AWS by default**. Supply authorized cloudreachableproviderURL/model/key in serversecretenvironment, or authorizeinstallingprovideronVPS. Do not expose localrouter publicly as shortcut.
8. Slacktestapp config securely: SLACK_APP_TOKEN withconnections:write, SLACK_BOT_TOKEN matchingteam, signingsecretifHTTPcallbacks; appSocketMode/eventsubscriptions andbotchannelmembership. Operatorbindsenrolledchannelandverifiedusers,notarbitraryprivateinbox.
9. Trellosandboxboard/list/memberIDs andserverkey/tokenwithwriteauthorization ifactualsyncdesired. OptionalTelegramBotFathertoken andauthorizedchat/user forbotdemo.
10. Spendinglimits: instancealreadyowneddoesnotauthorizepaidnewresources,elasticIPcharges,domainsorproviderusagebeyondagreedtests. No resourcepurchasewithoutpermission.

## First remote action after access is authorized
Read-only identity/OS/disk/memory/listeningports/container inventory; showplanandconflicts. Preserveexistingservices. Copy/pullprivatecodeusingauthorizedcredentialmethod,configureignored.env,applymigrations,bringupapp/Postgres/workers,configureHTTPSproxyandhealth. Verifyfromexternalnetwork,runSlackmessage→liveAI→samecanonicaltask→Trellocardupdate ifcredentials. OnlythenpublishactualURLinuserguide/pitch.

## PR handoff
Every deploymentchange: destination, changedfiles/services,commands,result,rollback,knownlimits. Credentialsnevercommitted/logged/recorded. PRstatusdraftuntiltests/externalURLactuallyverified. Existinglocalresultsare notcloudproof.
