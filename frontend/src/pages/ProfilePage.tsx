import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Navbar } from '../components/layout/Navbar';
import { Input } from '../components/ui/Input';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { showToast } from '../components/ui/Toast';
import { useAuthStore } from '../store/authStore';
import apiClient from '../services/apiClient';

export default function ProfilePage() {
  const { user, setUser } = useAuthStore();
  const [displayName, setDisplayName] = useState(user?.displayName ?? '');
  const [jlptLevel, setJlptLevel] = useState(user?.jlptLevel ?? 'N5');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (user) {
      setDisplayName(user.displayName ?? '');
      setJlptLevel(user.jlptLevel ?? 'N5');
    }
  }, [user]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await apiClient.put('/api/v1/users/profile', { displayName, jlptLevel });
      setUser(res.data);
      showToast('Đã lưu thông tin', 'success');
    } catch {
      showToast('Lưu thất bại', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-2xl mx-auto px-4 py-10">
        <h1 className="text-2xl font-bold text-gray-800 mb-6">Hồ sơ cá nhân</h1>
        <Card>
          <form onSubmit={handleSave} className="flex flex-col gap-5">
            <Input label="Email" value={user?.email ?? ''} disabled />
            <Input
              label="Tên hiển thị"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-gray-700">Trình độ JLPT</label>
              <select
                value={jlptLevel}
                onChange={(e) => setJlptLevel(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:border-blue-500 outline-none"
              >
                {['N5', 'N4', 'N3', 'N2', 'N1'].map((l) => (
                  <option key={l} value={l}>{l}</option>
                ))}
              </select>
            </div>
            <div className="flex gap-3">
              <Button type="submit" loading={saving}>Lưu thay đổi</Button>
              <Link to="/profile/change-password">
                <Button type="button" variant="secondary">Đổi mật khẩu</Button>
              </Link>
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
}
