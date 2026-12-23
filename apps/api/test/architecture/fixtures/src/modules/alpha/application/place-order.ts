import { betaApi } from '../../beta/index';
import { orderName } from '../domain/order';

export const placeOrder = `${orderName}:${betaApi}`;
