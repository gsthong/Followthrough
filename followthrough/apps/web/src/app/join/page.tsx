import { redirect } from 'next/navigation';
// The invite code is removed from the address bar after use; a reload lands here.
export default function JoinWithoutCode() { redirect('/'); }
