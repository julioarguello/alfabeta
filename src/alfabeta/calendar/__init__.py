"""The family calendar written from the agenda, on the student's timetable (spec 003).

`model` holds the values, `timetable` reads the configuration and places events, `events` gives each
agenda entry its events and their Spanish words, `records` keeps what a run learns per item, `sync`
writes the differences, `legacy` reports and deletes the connector's old all-day events on command,
and `cli` is `calendar sync` and `calendar delete-legacy`.
"""
