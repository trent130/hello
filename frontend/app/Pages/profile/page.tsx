'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { Bell, CheckCircle, Shield, User } from 'lucide-react';
import { apiClient } from '@/app/libs/api';
import { useAuth } from '@/app/Pages/API/authCheck';

interface AccountProfile {
  id: string;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  user_type: string;
  provider_status: string;
}

type ProfileTab = 'personal' | 'provider' | 'preferences';

const roleLabels: Record<string, string> = {
  customer: 'Seeker',
  agent: 'Agent',
  proplord: 'Property owner',
  landlord: 'Landlord',
};

const providerStatusLabels: Record<string, string> = {
  none: 'Not a provider',
  pending: 'Application under review',
  approved: 'Approved provider',
  rejected: 'Application rejected',
};

export default function AccountProfilePage() {
  const { user, loading: authLoading } = useAuth();
  const [activeTab, setActiveTab] = useState<ProfileTab>('personal');
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchProfile = useCallback(async () => {
    if (!user) {
      setLoading(false);
      return;
    }
    try {
      setLoading(true);
      setError(null);
      const data = await apiClient.get<AccountProfile>('/user/api/v1/auth/me/');
      setProfile(data);
    } catch (err) {
      console.error('Failed to load account profile', err);
      setError(err instanceof Error ? err.message : 'Failed to load account profile');
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void fetchProfile();
  }, [fetchProfile]);

  const fullName = [profile?.first_name, profile?.last_name].filter(Boolean).join(' ');
  const displayName = fullName || profile?.username || 'Your account';
  const isProvider = profile ? profile.user_type !== 'customer' : false;

  if (authLoading) {
    return (
      <div className="min-h-screen bg-gray-50">
        <div className="mx-auto max-w-7xl px-4 pt-32">
          <div className="h-10 w-64 animate-pulse rounded bg-muted motion-reduce:animate-none" />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-gray-50">
        <main className="mx-auto max-w-xl px-4 pb-16 pt-32 text-center">
          <div className="rounded-2xl bg-white p-8 shadow-sm">
            <h1 className="text-2xl font-bold text-gray-900">Account profile</h1>
            <p className="mt-2 text-gray-600">Sign in to see your account details.</p>
            <Link
              href="/login?next=/Pages/profile"
              className="mt-5 inline-block rounded-lg bg-emerald-700 px-5 py-2.5 font-semibold text-white"
            >
              Sign in
            </Link>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      <header className="bg-white pb-10 pt-24 shadow-sm">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <div className="flex items-center space-x-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-100">
              <User className="h-6 w-6 text-indigo-600" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-gray-900">{displayName}</h1>
              <p className="text-sm text-gray-500">
                {roleLabels[profile?.user_type ?? ''] ?? 'Account'}
              </p>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        {error && (
          <div className="mb-6 rounded-md border border-destructive bg-destructive/10 p-4 text-destructive">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
          <nav className="lg:col-span-1">
            <div className="rounded-lg bg-white p-4 shadow-sm">
              <ul className="space-y-2">
                {[
                  { id: 'personal', icon: User, label: 'Personal information' },
                  { id: 'provider', icon: Shield, label: 'Provider status' },
                  { id: 'preferences', icon: Bell, label: 'Preferences' },
                ].map((item) => (
                  <li key={item.id}>
                    <button
                      onClick={() => setActiveTab(item.id as ProfileTab)}
                      aria-pressed={activeTab === item.id}
                      className={`flex w-full items-center space-x-3 rounded-md px-4 py-2 text-sm ${
                        activeTab === item.id
                          ? 'bg-indigo-50 text-indigo-600'
                          : 'text-gray-700 hover:bg-gray-50'
                      }`}
                    >
                      <item.icon className="h-5 w-5" />
                      <span>{item.label}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </nav>

          <div className="space-y-6 lg:col-span-3">
            {loading ? (
              <div className="rounded-lg bg-white p-6 shadow-sm">
                <div className="h-6 w-1/3 animate-pulse rounded bg-muted motion-reduce:animate-none" />
                <div className="mt-4 space-y-2">
                  <div className="h-4 w-full animate-pulse rounded bg-muted motion-reduce:animate-none" />
                  <div className="h-4 w-2/3 animate-pulse rounded bg-muted motion-reduce:animate-none" />
                </div>
              </div>
            ) : (
              <>
                {activeTab === 'personal' && (
                  <div className="rounded-lg bg-white p-6 shadow-sm">
                    <h2 className="mb-6 text-xl font-semibold">Personal information</h2>
                    <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                      <div>
                        <p className="block text-sm font-medium text-gray-700">Full name</p>
                        <p className="mt-1 text-gray-900">{fullName || '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-gray-700">Username</p>
                        <p className="mt-1 text-gray-900">{profile?.username ?? '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-gray-700">Email</p>
                        <p className="mt-1 text-gray-900">{profile?.email ?? '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-gray-700">Account type</p>
                        <p className="mt-1 text-gray-900">
                          {roleLabels[profile?.user_type ?? ''] ?? profile?.user_type ?? '—'}
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === 'provider' && (
                  <div className="rounded-lg bg-white p-6 shadow-sm">
                    <h2 className="mb-6 text-xl font-semibold">Provider status</h2>
                    <div className="flex items-center space-x-3">
                      {profile?.provider_status === 'approved' ? (
                        <CheckCircle className="h-5 w-5 text-green-600" />
                      ) : (
                        <Shield className="h-5 w-5 text-indigo-500" />
                      )}
                      <span className="text-sm text-gray-700">
                        {providerStatusLabels[profile?.provider_status ?? ''] ??
                          profile?.provider_status ??
                          'Unknown'}
                      </span>
                    </div>
                    <p className="mt-4 text-sm text-gray-500">
                      Provider applications are reviewed from the provider workspace.
                    </p>
                    <Link
                      href="/provider/listings"
                      className="mt-4 inline-flex items-center rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm"
                    >
                      {isProvider ? 'Manage listings' : 'Apply to become a provider'}
                    </Link>
                  </div>
                )}

                {activeTab === 'preferences' && (
                  <div className="rounded-lg bg-white p-6 shadow-sm">
                    <h2 className="mb-6 text-xl font-semibold">Communication preferences</h2>
                    <div className="space-y-6">
                      <div>
                        <p className="text-base font-medium text-gray-900">Notification methods</p>
                        <div className="mt-4 space-y-4">
                          <div className="flex items-center">
                            <input
                              id="pref-email"
                              type="checkbox"
                              className="h-4 w-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                              defaultChecked
                            />
                            <label htmlFor="pref-email" className="ml-3 text-sm text-gray-700">
                              Email notifications
                            </label>
                          </div>
                          <div className="flex items-center">
                            <input
                              id="pref-sms"
                              type="checkbox"
                              className="h-4 w-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                              defaultChecked
                            />
                            <label htmlFor="pref-sms" className="ml-3 text-sm text-gray-700">
                              SMS notifications
                            </label>
                          </div>
                          <div className="flex items-center">
                            <input
                              id="pref-push"
                              type="checkbox"
                              className="h-4 w-4 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                            />
                            <label htmlFor="pref-push" className="ml-3 text-sm text-gray-700">
                              Push notifications
                            </label>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
