import type { Db } from "./db";

interface ApplicantRow {
  applicantName: string;
  loanAmountCents: number;
}

export async function findApplicantsByName(db: Db, applicantName: string): Promise<ApplicantRow[]> {
  return db.query<ApplicantRow>(
    "SELECT applicant_name, loan_amount_cents FROM loans WHERE applicant_name = '" + applicantName + "'",
  );
}
