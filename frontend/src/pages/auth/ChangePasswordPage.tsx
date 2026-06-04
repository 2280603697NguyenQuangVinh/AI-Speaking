import { useState } from 'react';
import { Navbar } from '../../components/layout/Navbar';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { showToast } from '../../components/ui/Toast';
import apiClient from '../../services/apiClient';

export default function ChangePasswordPage() {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (next.length < 6) {
      showToast('Mật khẩu mới phải ít nhất 6 ký tự', 'error');
      return;
    }
    setLoading(true);
    try {
      await apiClient.post('/auth/change-password', {
        current_password: current,
        new_password: next,
      });
      showToast('Đổi mật khẩu thành công', 'success');
      setCurrent('');
      setNext('');
    } catch {
      showToast('Mật khẩu hiện tại không đúng', 'error');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <Navbar />
      <div className="max-w-md mx-auto px-4 py-12">
        <h1 className="text-2xl font-bold text-gray-800 mb-6">Đổi mật khẩu</h1>
        <div className="bg-white rounded-xl border border-gray-200 p-6">
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <Input
              label="Mật khẩu hiện tại"
              type="password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              required
            />
            <Input
              label="Mật khẩu mới"
              type="password"
              value={next}
              onChange={(e) => setNext(e.target.value)}
              minLength={6}
              required
            />
            <Button type="submit" loading={loading} className="mt-2">
              Lưu thay đổi
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
