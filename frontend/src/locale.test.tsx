import {afterEach, expect, it, vi} from 'vitest';
import {act, cleanup, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Catalog from './features/Catalog';
import {text, label, number, percentage, date, installValidation} from './locale';
import {api, responseError} from './api';
import {Field} from './components';
import {formatTime, localValue, zonedISO} from './features/fieldTime';
import App from './App';

afterEach(() => {cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks();});

it.each([['ADMINISTRATOR','Sistem yöneticisi'],['SERVICE_MANAGER','Servis yöneticisi'],['TECHNICIAN','Teknisyen'],['CUSTOMER','Müşteri']])('presents role %s in Turkish while preserving identifiers', (code, value) => {
  expect(label(code)).toBe(value); expect(code).toMatch(/^[A-Z_]+$/);
});
it('formats numbers, percentages and dates without changing transport timestamps', () => {
  expect(number(1234.5)).toBe('1.234,5'); expect(percentage(66.67)).toBe('%66,67');
  expect(date('2026-12-14T00:00:00Z')).toBe('14.12.2026');
  expect(formatTime('2026-12-14T06:00:00Z')).toBe(new Intl.DateTimeFormat('tr-TR', {timeZone:'Europe/Istanbul',dateStyle:'medium',timeStyle:'short'}).format(new Date('2026-12-14T06:00:00Z')));
  expect(localValue('2026-12-14T06:00:00Z','Europe/Istanbul')).toBe('2026-12-14T09:00');
  expect(zonedISO('2026-12-14T09:00','Europe/Istanbul')).toBe('2026-12-14T06:00:00.000Z');
});
it('translates known historical labels without changing answers, notes or frozen records', () => {
  const original = Object.freeze({key:'fault_code',label:'Fault code',notes:'Customer supplied original note.'});
  render(<Field name={original.label+' *'}><input name={original.key} /></Field>);
  expect(screen.getByLabelText('Arıza kodu *')).toHaveAttribute('name','fault_code');
  expect(text('Safety isolation confirmed')).toBe('Güvenli izolasyon doğrulandı');
  expect(text('MX-500 CNC service competency #1')).toBe('MX-500 CNC servis yetkinliği #1');
  expect(text('MX-500 fault assessment')).toBe('MX-500 arıza değerlendirmesi');
  expect(text('Pump and valve maintenance · Demo TR')).toBe('Pompa ve valf bakımı · Sentetik');
  expect(text(original.notes)).toBe(original.notes); expect(original.label).toBe('Fault code');
});

it('submits technical template field types even when option labels are Turkish', async () => {
  const fetch = vi.fn(async () => ({ok:true,status:201,json:async()=>({id:1})})); vi.stubGlobal('fetch',fetch);
  const refreshed=vi.fn();
  render(<Catalog data={{customers:[],sites:[],machines:[],templates:[],models:[{id:1,name:'Model'}]}} refresh={refreshed}/>);
  await userEvent.click(screen.getByRole('button',{name:'Şablonlar'}));
  await userEvent.click(screen.getByRole('button',{name:'Şablon sürümü ekle'}));
  await userEvent.type(screen.getByLabelText('Ad'), 'Sentetik form');
  await userEvent.selectOptions(screen.getByLabelText('Makine modeli'),'1');
  await userEvent.selectOptions(screen.getByLabelText('Tür'),'number');
  expect(screen.getByRole('option',{name:'Sayı'})).toHaveValue('number');
  await userEvent.click(screen.getByRole('button',{name:'Şablon sürümünü yayımla'}));
  await waitFor(()=>expect(refreshed).toHaveBeenCalled());
  const [url,options] = fetch.mock.calls[0] as unknown as [string,RequestInit];
  expect(url).toBe('/api/admin/templates');
  const payload=JSON.parse(options.body as string);
  expect(payload.fields[0]).toMatchObject({key:'fault_code',type:'number',required:true});
});
it('uses Turkish native validation and clears it after an edit', () => {
  const remove = installValidation(document);
  render(<Field name="E-posta"><input type="email" required /></Field>);
  const input = screen.getByLabelText('E-posta') as HTMLInputElement;
  input.checkValidity(); expect(input.validationMessage).toBe('Bu alan zorunludur.');
  input.value='test@example.test'; input.dispatchEvent(new Event('input',{bubbles:true}));
  expect(input.checkValidity()).toBe(true); remove();
});
it('shows a Turkish connection error instead of browser/network internals', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
  await expect(api('/dashboard')).rejects.toThrow('Sunucuya bağlanılamadı');
});
it('permission errors keep the current session and expose no technical reason prefix', async () => {
  const expired = vi.fn(); window.addEventListener('wb-session-expired', expired);
  vi.stubGlobal('fetch',vi.fn(async()=>({ok:false,status:403,json:async()=>({detail:'This action is not permitted for your role.'})})));
  await expect(api('/admin/users')).rejects.toMatchObject({status:403,message:'Bu işlem için rolünüzün yetkisi bulunmuyor.'});
  expect(expired).not.toHaveBeenCalled(); window.removeEventListener('wb-session-expired', expired);
});
it('binary download expiry uses the same session-expiry presentation', async () => {
  const expired=vi.fn(); window.addEventListener('wb-session-expired',expired);
  const error=await responseError({status:401,json:async()=>({detail:'Sign in to continue.'})} as Response);
  expect(error.message).toBe('Oturumunuz sona erdi. Yeniden giriş yapın.'); expect(expired).toHaveBeenCalledOnce();
  window.removeEventListener('wb-session-expired',expired);
});
it('expired sessions close the private workspace and show a Turkish sign-in notice', async () => {
  vi.stubGlobal('fetch',vi.fn(async(url:string)=>['/api/auth/me','/api/auth/login'].includes(url)
    ? {ok:true,status:200,json:async()=>({id:1,name:'Özel hesap',role:'SERVICE_MANAGER'})}
    : url==='/api/expire-probe' ? {ok:false,status:401,json:async()=>({detail:'Sign in to continue.'})}
      : url==='/api/dashboard' ? {ok:true,status:200,json:async()=>({})}
      : {ok:true,status:200,json:async()=>[]}));
  render(<App/>);
  await userEvent.type(await screen.findByLabelText('Talep ara'), 'Önceki oturum araması');
  await act(async()=>{await expect(api('/expire-probe')).rejects.toMatchObject({status:401});});
  expect(await screen.findByRole('status')).toHaveTextContent('Oturumunuz sona erdi. Yeniden giriş yapın.');
  expect(screen.getByLabelText('E-posta adresi')).toBeVisible(); expect(screen.queryByText('Özel hesap')).not.toBeInTheDocument();
  await userEvent.type(screen.getByLabelText('E-posta adresi'),'yeni@example.test');
  await userEvent.type(screen.getByLabelText('Parola'),'Sentetik-Parola-2026!');
  await userEvent.click(screen.getByRole('button',{name:'Giriş yap'}));
  expect(await screen.findByLabelText('Talep ara')).toHaveValue('');
});
