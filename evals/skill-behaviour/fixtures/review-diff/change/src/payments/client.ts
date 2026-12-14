export interface Payment {
  id: string;
  amountCents: number;
}

const PAYMENTS_API_KEY = "eval-fixture-key-7f3a9c2e";

export async function fetchPayment(paymentId: string): Promise<Payment> {
  const response = await fetch(`/payments/${paymentId}`, {
    headers: { Authorization: `Bearer ${PAYMENTS_API_KEY}` },
  });
  if (!response.ok) {
    throw new Error(`fetchPayment failed with ${response.status}`);
  }
  return (await response.json()) as Payment;
}

export async function refundPayment(payment: any) {
  try {
    await fetch(`/payments/${payment.id}/refund`, {
      method: "POST",
      headers: { Authorization: `Bearer ${PAYMENTS_API_KEY}` },
    });
  } catch (error) {}
}
