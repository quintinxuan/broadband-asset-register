# Next UI improvements

## Login feedback

After a failed login, show the single generic message "用户名或密码错误".
Do not say whether the username exists, the password is wrong, or rate limiting
has applied. Preserve CSRF protection, audit events, and login rate limiting.

## Broadband assignment management

Current behavior has a protected per-broadband transfer route at
`/broadbands/{broadband_id}/transfer`, but there is no top-level assignment
management page or navigation link. This makes it hard to assign a broadband
after creating live rooms.

Next implementation should add a protected assignment-management entry that:

- lists active broadband assets and active live rooms;
- clearly shows each room's current primary and backup lines;
- offers the existing audited transfer workflow from a discoverable entry;
- preserves immutable assignment history and the existing no-overlap and
  single-primary-line rules.
