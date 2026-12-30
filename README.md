# Summer 2027 engineering internships

A page with three tabs: Materials, Mechanical, and Aero/chemical/mixed. It updates itself every night around 12:00 am Eastern.

- **Add a company:** put its name and any job link in `companies.txt`.
- **Update now:** Actions tab > Update tracker > Run workflow.
- **Change how jobs are sorted:** edit `rules.py`, then raise `RULES_VERSION` by one so skipped jobs are read again.

How it sorts: it reads each posting, finds the sentences about degrees, and uses the majors named there. If several fit, or it says only "engineering", the job goes in the third tab. US jobs only.

It finds company job boards through the [SimplifyJobs list](https://github.com/SimplifyJobs/Summer2027-Internships). Employers with their own custom job sites are not covered.
