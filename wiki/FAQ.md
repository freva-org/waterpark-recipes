# FAQ

**Do I need an account on DKRZ's computers?**
No. You write the recipe on your own computer and open a pull request. The team
converts the data.

**My data is only on my institute's computer. Can I still add it?**
Yes. You run the conversion yourself and write to a staging folder for which
you get a key. The team checks it and publishes it. This is also the best way
if you produce the data and want to keep it up to date. See
[staging](https://github.com/freva-org/waterpark-recipes/blob/main/docs/staging.md).

**How large can a dataset be?**
Ask in the issue. We have converted datasets from a few hundred GB to tens of
TB. The size on the hub depends on the grid level and the number of variables;
the team estimates it from a short test.

**Why HEALPix and not the original grid?**
One grid for everything means one program can read, compare and plot any two
datasets, and every cell has the same area. The original values are averaged
into the new cells, so means over regions stay right.

**Will my values change?**
They are averaged into the new grid cells and rounded to the precision that
carries information. A mean over a region stays the same within a small
fraction; single values at a point are cell averages, not the original
pixels. The check compares global means with the source.

**I found an error in a published dataset.**
Open an issue. The fix becomes a new version (`wp2`) next to the old one; the
old one stays as it is, see [The rules](The-rules).

**How long until my dataset is online?**
After the merge, the team runs a short test and then the full conversion, which
takes from hours to days. The dataset shows up in the catalogue at the next
crawl after it is written (twice a day).

**Can I add more time steps later?**
Yes, that is the one change allowed to a published store. Either you add them
yourself (we arrange a key for your staging folder), or we do it on a schedule.
Say which in the issue. See [Keeping datasets up to date](Keeping-datasets-up-to-date).

**Can an agent write the whole recipe?**
Most of it, yes. You check the licence, the units and the picture yourself. See
[Working with agents](Working-with-agents).

**Where is my dataset in the list?**
The table in the README is made from the recipes after every merge, so it
appears there on its own.
