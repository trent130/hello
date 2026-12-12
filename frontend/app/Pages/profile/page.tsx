'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCircle, Shield, User } from 'lucide-react';
import { apiClient } from '@/app/libs/api';
import { useAuth } from '@/app/Pages/API/AuthProvider';
import { Alert, Badge, Button, Label, Skeleton } from '@/app/Components/ui';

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

function providerStatusVariant(status: string | undefined): 'neutral' | 'success' | 'warning' | 'destructive' {
  if (status === 'approved') return 'success';
  if (status === 'pending') return 'warning';
  if (status === 'rejected') return 'destructive';
  return 'neutral';
}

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
      <div className="min-h-screen bg-background">
        <div className="mx-auto max-w-7xl px-4 pt-10">
          <Skeleton className="h-10 w-64" />
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-background">
        <main className="mx-auto max-w-xl px-4 pb-16 pt-10 text-center">
          <div className="rounded-sheet border border-border bg-surface p-8 shadow-card">
            <h1 className="font-display text-2xl font-bold text-foreground">Account profile</h1>
            <p className="mt-2 text-muted-foreground">Sign in to see your account details.</p>
            <Button href="/login?next=/Pages/profile" className="mt-5">
              Sign in
            </Button>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b border-border bg-surface pb-10">
        <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
          <div className="flex items-center space-x-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-soft">
              <User className="h-6 w-6 text-brand" aria-hidden="true" />
            </div>
            <div>
              <h1 className="font-display text-2xl font-bold text-foreground">{displayName}</h1>
              <p className="text-sm text-muted-foreground">
                {roleLabels[profile?.user_type ?? ''] ?? 'Account'}
              </p>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        {error && (
          <Alert variant="destructive" className="mb-6">
            {error}
          </Alert>
        )}

        <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
          <nav className="lg:col-span-1" aria-label="Profile sections">
            <div className="rounded-sheet border border-border bg-surface p-4 shadow-card">
              <ul className="space-y-2">
                {[
                  { id: 'personal', icon: User, label: 'Personal information' },
                  { id: 'provider', icon: Shield, label: 'Provider status' },
                  { id: 'preferences', icon: Bell, label: 'Preferences' },
                ].map((item) => (
                  <li key={item.id}>
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => setActiveTab(item.id as ProfileTab)}
                      aria-pressed={activeTab === item.id}
                      className={`w-full justify-start gap-3 px-4 ${
                        activeTab === item.id ? 'bg-brand-soft text-brand hover:bg-brand-soft' : ''
                      }`}
                    >
                      <item.icon className="h-5 w-5" aria-hidden="true" />
                      <span>{item.label}</span>
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          </nav>

          <div className="space-y-6 lg:col-span-3">
            {loading ? (
              <div className="rounded-sheet border border-border bg-surface p-6 shadow-card">
                <Skeleton className="h-6 w-1/3" />
                <div className="mt-4 space-y-2">
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-2/3" />
                </div>
              </div>
            ) : (
              <>
                {activeTab === 'personal' && (
                  <div className="rounded-sheet border border-border bg-surface p-6 shadow-card">
                    <h2 className="mb-6 font-display text-xl font-semibold text-foreground">Personal information</h2>
                    <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
                      <div>
                        <p className="block text-sm font-medium text-muted-foreground">Full name</p>
                        <p className="mt-1 text-foreground">{fullName || '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-muted-foreground">Username</p>
                        <p className="mt-1 text-foreground">{profile?.username ?? '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-muted-foreground">Email</p>
                        <p className="mt-1 text-foreground">{profile?.email ?? '—'}</p>
                      </div>
                      <div>
                        <p className="block text-sm font-medium text-muted-foreground">Account type</p>
                        <p className="mt-1 text-foreground">
                          {roleLabels[profile?.user_type ?? ''] ?? profile?.user_type ?? '—'}
                        </p>
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === 'provider' && (
                  <div className="rounded-sheet border border-border bg-surface p-6 shadow-card">
                    <h2 className="mb-6 font-display text-xl font-semibold text-foreground">Provider status</h2>
                    <div className="flex items-center space-x-3">
                      {profile?.provider_status === 'approved' ? (
                        <CheckCircle className="h-5 w-5 text-success" aria-hidden="true" />
                      ) : (
                        <Shield className="h-5 w-5 text-brand" aria-hidden="true" />
                      )}
                      <Badge variant={providerStatusVariant(profile?.provider_status)}>
                        {providerStatusLabels[profile?.provider_status ?? ''] ??
                          profile?.provider_status ??
                          'Unknown'}
                      </Badge>
                    </div>
                    <p className="mt-4 text-sm text-muted-foreground">
                      Provider applications are reviewed from the provider workspace.
                    </p>
                    <Button href="/provider/listings" className="mt-4">
                      {isProvider ? 'Manage listings' : 'Apply to become a provider'}
                    </Button>
                  </div>
                )}

                {activeTab === 'preferences' && (
                  <div className="rounded-sheet border border-border bg-surface p-6 shadow-card">
                    <h2 className="mb-6 font-display text-xl font-semibold text-foreground">Communication preferences</h2>
                    <div className="space-y-6">
                      <div>
                        <p className="text-base font-medium text-foreground">Notification methods</p>
                        <div className="mt-4 space-y-4">
                          <div className="flex items-center">
                            <input
                              id="pref-email"
                              type="checkbox"
                              className="h-4 w-4 rounded border-input accent-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                              defaultChecked
                            />
                            <Label htmlFor="pref-email" className="ml-3 flex min-h-11 cursor-pointer items-center text-sm font-normal text-foreground">
                              Email notifications
                            </Label>
                          </div>
                          <div className="flex items-center">
                            <input
                              id="pref-sms"
                              type="checkbox"
                              className="h-4 w-4 rounded border-input accent-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                              defaultChecked
                            />
                            <Label htmlFor="pref-sms" className="ml-3 flex min-h-11 cursor-pointer items-center text-sm font-normal text-foreground">
                              SMS notifications
                            </Label>
                          </div>
                          <div className="flex items-center">
                            <input
                              id="pref-push"
                              type="checkbox"
                              className="h-4 w-4 rounded border-input accent-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                            />
                            <Label htmlFor="pref-push" className="ml-3 flex min-h-11 cursor-pointer items-center text-sm font-normal text-foreground">
                              Push notifications
                            </Label>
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
