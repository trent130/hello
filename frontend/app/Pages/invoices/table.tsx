"use client";
import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient } from '@/app/libs/api';

interface PaymentSummary {
  id: number;
  price: string;
  payment_mode: string;
  description: string;
  added_at: string;
}

// Mirrors payment.serializers.TransactionSerializer.
interface TransactionRecord {
  id: number;
  amount: string;
  date_paid: string;
  transaction_desc: string;
  status: string;
  transaction_type: string;
  payment: number;
  payment_details: PaymentSummary;
}

interface InvoicesTableProps {
  currentPage: number;
}

export default function InvoicesTable({ currentPage }: InvoicesTableProps) {
  const [transactions, setTransactions] = useState<TransactionRecord[]>([]);
  const [totalCount, setTotalCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchTransactions = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const params: Record<string, string> = { page: String(currentPage) };

      const response = await apiClient.get<
        TransactionRecord[] | { results: TransactionRecord[]; count?: number }
      >('/payment/transactions/', {
        authenticated: true,
        query: params,
      });

      const records = Array.isArray(response) ? response : response?.results ?? [];
      const count = Array.isArray(response) ? null : response?.count ?? null;

      setTransactions(records);
      setTotalCount(count);
    } catch (err) {
      console.error('Failed to fetch invoices', err);
      setError(err instanceof Error ? err.message : 'Failed to fetch invoices');
      setTransactions([]);
      setTotalCount(null);
    } finally {
      setLoading(false);
    }
  }, [currentPage]);

  useEffect(() => {
    void fetchTransactions();
  }, [fetchTransactions]);

  const formattedTotal = useMemo(() => {
    if (totalCount === null) {
      return transactions.length;
    }
    return totalCount;
  }, [transactions.length, totalCount]);

  if (loading) {
    return (
      <div className="rounded-md border bg-muted/40 p-4 text-sm text-muted-foreground">
        Loading invoices...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-md border border-destructive bg-destructive/10 p-4 text-destructive">
        {error}
      </div>
    );
  }

  return (
    <div className="rounded-lg border bg-white shadow-sm">
      <div className="flex items-center justify-between px-4 py-3 text-sm text-muted-foreground">
        <span>Showing {transactions.length} of {formattedTotal} invoices</span>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-gray-200">
          <thead className="bg-gray-50">
            <tr>
              <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-500">Invoice</th>
              <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-500">Description</th>
              <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-500">Status</th>
              <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-500">Total</th>
              <th scope="col" className="px-6 py-3 text-left text-xs font-medium uppercase tracking-wider text-gray-500">Paid</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-200 bg-white">
            {transactions.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-6 py-8 text-center text-sm text-muted-foreground">
                  No invoices found.
                </td>
              </tr>
            ) : (
              transactions.map((transaction) => (
                <tr key={transaction.id}>
                  <td className="whitespace-nowrap px-6 py-4 text-sm font-medium text-gray-900">
                    #{transaction.payment_details?.id ?? transaction.payment}
                  </td>
                  <td className="px-6 py-4 text-sm text-gray-700">
                    {transaction.payment_details?.description || transaction.transaction_desc}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm text-gray-700 capitalize">
                    {transaction.status || transaction.transaction_type}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm text-gray-900">
                    {Intl.NumberFormat('en-KE', {
                      style: 'currency',
                      currency: 'KES',
                    }).format(Number(transaction.amount))}
                  </td>
                  <td className="whitespace-nowrap px-6 py-4 text-sm text-gray-500">
                    {new Date(transaction.date_paid).toLocaleString()}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
