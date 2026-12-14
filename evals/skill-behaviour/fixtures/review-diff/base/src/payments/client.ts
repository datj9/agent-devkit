export interface Payment {
  id: string;
  amountCents: number;
}

export async function fetchPayment(paymentId: string): Promise<Payment> {
  const response = await fetch(`/payments/${paymentId}`);
  if (!response.ok) {
    throw new Error(`fetchPayment failed with ${response.status}`);
  }
  return (await response.json()) as Payment;
}
